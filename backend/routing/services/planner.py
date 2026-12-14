"""Trip planning orchestrator combining routing, checkpoints, weather, and risk."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from .geocoding import geocode_place
from .geometry import build_corridor_grid, sample_route_checkpoints
from .risk import evaluate_checkpoint_risk, rank_routes, summarize_route_risk
from .routes_api import fetch_three_routes
from .weather_api import fetch_weather_forecasts, interpolate_weather_at

ALLOWED_INTERVALS = (10, 25, 50)


def parse_departure_datetime(raw_iso: str) -> datetime:
    """Parse an ISO-8601 departure timestamp into timezone-aware UTC datetime."""
    cleaned = raw_iso.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _downsample_for_display(coords: list[list[float]], max_points: int = 900) -> list[list[float]]:
    if len(coords) <= max_points:
        return coords
    step = (len(coords) - 1) / (max_points - 1)
    sampled = [coords[int(round(i * step))] for i in range(max_points - 1)]
    sampled.append(coords[-1])
    return sampled


def plan_weather_aware_routes(
    origin_input: str | dict[str, Any],
    destination_input: str | dict[str, Any],
    departure_iso: str,
    load_weight_lb: float,
    interval_miles: int = 25,
) -> dict[str, Any]:
    """Generate 3 weather-evaluated truck routes and a 0-48h corridor heatmap."""
    if interval_miles not in ALLOWED_INTERVALS:
        raise ValueError(f"interval_miles must be one of {ALLOWED_INTERVALS}.")
    if load_weight_lb < 0 or load_weight_lb > 200000:
        raise ValueError("load_weight_lb must be between 0 and 200,000 lb.")

    departure_dt = parse_departure_datetime(departure_iso)

    origin = (
        origin_input
        if isinstance(origin_input, dict) and "lat" in origin_input and "lon" in origin_input
        else geocode_place(str(origin_input))
    )
    destination = (
        destination_input
        if isinstance(destination_input, dict)
        and "lat" in destination_input
        and "lon" in destination_input
        else geocode_place(str(destination_input))
    )

    raw_routes = fetch_three_routes(origin, destination)

    # 1. Sample checkpoints at 10/25/50-mile intervals along each route
    route_checkpoints: list[list[dict[str, Any]]] = []
    max_elapsed_hours = 48.0
    for route in raw_routes:
        cps, actual_miles = sample_route_checkpoints(
            coordinates=route["coordinates"],
            total_duration_seconds=route["duration_seconds"],
            departure_dt=departure_dt,
            interval_miles=interval_miles,
            legs=route.get("legs"),
        )
        route["distance_miles"] = round(actual_miles, 1)
        route_checkpoints.append(cps)
        if cps:
            max_elapsed_hours = max(max_elapsed_hours, cps[-1]["elapsed_hours"] + 2.0)

    # 2. Build corridor grid for 0-48 hour weather heatmap
    corridor_points = build_corridor_grid([r["coordinates"] for r in raw_routes], max_points=52)

    # 3. Batch-fetch weather for all route checkpoints + corridor grid points
    all_points: list[tuple[float, float]] = []
    cp_slices: list[tuple[int, int]] = []
    for cps in route_checkpoints:
        start_idx = len(all_points)
        all_points.extend((cp["lat"], cp["lon"]) for cp in cps)
        cp_slices.append((start_idx, len(all_points)))

    grid_start_idx = len(all_points)
    all_points.extend(corridor_points)

    all_series = fetch_weather_forecasts(
        points=all_points,
        departure_dt=departure_dt,
        max_horizon_hours=max(52, int(max_elapsed_hours) + 4),
    )

    # 4. Score every checkpoint using its truck ETA and load weight rules
    evaluated_routes: list[dict[str, Any]] = []
    for route, cps, (start_i, end_i) in zip(raw_routes, route_checkpoints, cp_slices):
        cp_series_list = all_series[start_i:end_i]
        enriched_cps: list[dict[str, Any]] = []
        for cp, series in zip(cps, cp_series_list):
            eta_dt = parse_departure_datetime(cp["eta_iso"])
            weather = interpolate_weather_at(series, eta_dt)
            risk = evaluate_checkpoint_risk(
                wind_mph=weather["wind_mph"],
                rain_in_hr=weather["rain_in_hr"],
                snow_in_hr=weather["snow_in_hr"],
                load_weight_lb=load_weight_lb,
            )
            enriched_cps.append(
                {
                    **cp,
                    "weather": weather,
                    "risk": {
                        "level": risk.level,
                        "score": risk.score,
                        "wind_level": risk.wind_level,
                        "rain_level": risk.rain_level,
                        "snow_level": risk.snow_level,
                        "dominant_factor": risk.dominant_factor,
                        "load_rule_applied": risk.load_rule_applied,
                    },
                }
            )

        duration_minutes = route["duration_seconds"] / 60.0
        summary = summarize_route_risk(
            checkpoints=enriched_cps,
            total_distance_miles=route["distance_miles"],
            duration_minutes=duration_minutes,
        )

        evaluated_routes.append(
            {
                "id": route["id"],
                "name": route["name"],
                "label": route["label"],
                "highway_summary": route.get("highway_summary", ""),
                "base_color": route["base_color"],
                "coordinates": _downsample_for_display(route["coordinates"]),
                "checkpoints": enriched_cps,
                "summary": summary,
            }
        )

    ranked_routes = rank_routes(evaluated_routes)

    # 5. Build 0-48h hourly heatmap frames along the corridor
    grid_series = all_series[grid_start_idx:]
    heatmap_frames: list[dict[str, Any]] = []
    for hour_offset in range(49):
        frame_dt = departure_dt + timedelta(hours=hour_offset)
        frame_points: list[dict[str, Any]] = []
        for (lat, lon), series in zip(corridor_points, grid_series):
            w = interpolate_weather_at(series, frame_dt)
            risk = evaluate_checkpoint_risk(
                wind_mph=w["wind_mph"],
                rain_in_hr=w["rain_in_hr"],
                snow_in_hr=w["snow_in_hr"],
                load_weight_lb=load_weight_lb,
            )
            frame_points.append(
                {
                    "lat": lat,
                    "lon": lon,
                    "score": risk.score,
                    "level": risk.level,
                    "wind_mph": w["wind_mph"],
                    "rain_in_hr": w["rain_in_hr"],
                    "snow_in_hr": w["snow_in_hr"],
                    "temp_f": w["temp_f"],
                }
            )
        heatmap_frames.append(
            {
                "hour": hour_offset,
                "timestamp_iso": frame_dt.isoformat(),
                "points": frame_points,
            }
        )

    return {
        "origin": origin,
        "destination": destination,
        "departure_iso": departure_dt.isoformat(),
        "load_weight_lb": load_weight_lb,
        "interval_miles": interval_miles,
        "routes": ranked_routes,
        "recommended_route_id": ranked_routes[0]["id"],
        "heatmap": {
            "grid_count": len(corridor_points),
            "hours": 48,
            "frames": heatmap_frames,
        },
    }
