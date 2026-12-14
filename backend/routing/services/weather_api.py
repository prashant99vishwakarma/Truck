"""Weather forecast client using Open-Meteo with batching and hourly interpolation."""

from __future__ import annotations

import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any

import requests
from django.core.cache import cache

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
BATCH_SIZE = 42
CM_PER_INCH = 2.54


class WeatherError(Exception):
    """Raised when weather forecast data cannot be fetched or covers out-of-range dates."""


def fetch_weather_forecasts(
    points: list[tuple[float, float]],
    departure_dt: datetime,
    max_horizon_hours: int = 96,
) -> list[dict[str, Any]]:
    """Fetch hourly weather forecasts for a list of (lat, lon) coordinates.

    Returns a list aligned with `points`, each element containing:
    {
      "times": [datetime_utc, ...],
      "wind_mph": [float, ...],
      "gusts_mph": [float, ...],
      "rain_in_hr": [float, ...],
      "snow_in_hr": [float, ...],
      "temp_f": [float, ...],
      "weather_code": [int, ...],
    }
    """
    if not points:
        return []

    now_utc = datetime.now(timezone.utc)
    dep_utc = departure_dt.astimezone(timezone.utc)
    end_needed_utc = dep_utc + timedelta(hours=max_horizon_hours)

    days_from_now = max(1, int((end_needed_utc - now_utc).total_seconds() // 86400) + 2)
    if days_from_now > 16:
        raise WeatherError(
            "Selected departure + trip duration exceeds the 16-day weather forecast horizon. "
            "Please select a departure date within the next 13 days."
        )

    past_days = 0
    if dep_utc < now_utc - timedelta(hours=2):
        days_ago = int((now_utc - dep_utc).total_seconds() // 86400) + 1
        if days_ago > 30:
            raise WeatherError(
                "Selected departure time is more than 30 days in the past. "
                "Please choose a current or upcoming departure date/time."
            )
        past_days = min(31, days_ago)

    chunks = [points[start : start + BATCH_SIZE] for start in range(0, len(points), BATCH_SIZE)]
    f_days = min(16, days_from_now)
    if len(chunks) == 1:
        return _fetch_chunk(chunks[0], forecast_days=f_days, past_days=past_days)

    results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=min(4, len(chunks))) as pool:
        for chunk_data in pool.map(
            lambda c: _fetch_chunk(c, forecast_days=f_days, past_days=past_days),
            chunks,
        ):
            results.extend(chunk_data)

    return results


def interpolate_weather_at(
    series: dict[str, Any],
    target_dt: datetime,
) -> dict[str, Any]:
    """Interpolate hourly weather metrics at target_dt (UTC)."""
    target_utc = target_dt.astimezone(timezone.utc)
    times: list[datetime] = series["times"]
    if not times:
        return {
            "wind_mph": 0.0,
            "gusts_mph": 0.0,
            "rain_in_hr": 0.0,
            "snow_in_hr": 0.0,
            "temp_f": 50.0,
            "weather_code": 0,
        }

    if target_utc <= times[0]:
        idx = 0
        frac = 0.0
        next_idx = 0
    elif target_utc >= times[-1]:
        idx = len(times) - 1
        frac = 0.0
        next_idx = idx
    else:
        lo, hi = 0, len(times) - 1
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if times[mid] <= target_utc:
                lo = mid
            else:
                hi = mid
        idx = lo
        next_idx = hi
        span = (times[hi] - times[lo]).total_seconds()
        frac = (target_utc - times[lo]).total_seconds() / span if span > 0 else 0.0

    def lerp(arr: list[float]) -> float:
        v0 = float(arr[idx])
        v1 = float(arr[next_idx])
        return v0 + frac * (v1 - v0)

    nearest_idx = idx if frac < 0.5 else next_idx
    return {
        "wind_mph": round(lerp(series["wind_mph"]), 1),
        "gusts_mph": round(lerp(series["gusts_mph"]), 1),
        "rain_in_hr": round(lerp(series["rain_in_hr"]), 3),
        "snow_in_hr": round(lerp(series["snow_in_hr"]), 3),
        "temp_f": round(lerp(series["temp_f"]), 1),
        "weather_code": int(series["weather_code"][nearest_idx]),
    }


def _fetch_chunk(
    chunk: list[tuple[float, float]],
    forecast_days: int,
    past_days: int,
) -> list[dict[str, Any]]:
    lats_str = ",".join(f"{lat:.3f}" for lat, _ in chunk)
    lons_str = ",".join(f"{lon:.3f}" for _, lon in chunk)
    raw_key = f"{lats_str}|{lons_str}|{forecast_days}|{past_days}"
    cache_key = "weather:" + hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:24]

    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    params: dict[str, Any] = {
        "latitude": lats_str,
        "longitude": lons_str,
        "hourly": "wind_speed_10m,wind_gusts_10m,rain,snowfall,temperature_2m,weather_code",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "temperature_unit": "fahrenheit",
        "timezone": "UTC",
        "forecast_days": forecast_days,
    }
    if past_days > 0:
        params["past_days"] = past_days

    try:
        resp = requests.get(OPEN_METEO_URL, params=params, timeout=15)
        if not resp.ok:
            raise WeatherError(f"Weather API returned HTTP {resp.status_code}.")
        payload = resp.json()
    except requests.RequestException as exc:
        raise WeatherError(f"Failed to contact weather service: {exc}") from exc

    items = payload if isinstance(payload, list) else [payload]
    if len(items) != len(chunk):
        raise WeatherError("Unexpected weather response cardinality from Open-Meteo.")

    parsed = [_parse_location_forecast(item) for item in items]
    cache.set(cache_key, parsed, timeout=900)
    return parsed


def _parse_location_forecast(item: dict[str, Any]) -> dict[str, Any]:
    hourly = item.get("hourly") or {}
    units = item.get("hourly_units") or {}
    raw_times = hourly.get("time") or []

    times = [
        datetime.fromisoformat(t).replace(tzinfo=timezone.utc)
        for t in raw_times
    ]

    snow_unit = (units.get("snowfall") or "cm").lower()
    snow_divisor = CM_PER_INCH if snow_unit == "cm" else 1.0

    def clean_floats(key: str, divisor: float = 1.0) -> list[float]:
        values = hourly.get(key) or []
        return [
            round((float(v) if v is not None else 0.0) / divisor, 4)
            for v in values
        ]

    raw_codes = hourly.get("weather_code") or []
    codes = [int(c) if c is not None else 0 for c in raw_codes]

    return {
        "times": times,
        "wind_mph": clean_floats("wind_speed_10m"),
        "gusts_mph": clean_floats("wind_gusts_10m"),
        "rain_in_hr": clean_floats("rain"),
        "snow_in_hr": clean_floats("snowfall", divisor=snow_divisor),
        "temp_f": clean_floats("temperature_2m"),
        "weather_code": codes,
    }
