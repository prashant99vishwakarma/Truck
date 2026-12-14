"""Geocoding service using Nominatim with Open-Meteo Geocoding fallback."""

from __future__ import annotations

import hashlib
from typing import Any

import requests
from django.core.cache import cache

USER_AGENT = "SpotterWeatherTruckRouting/1.0 (https://github.com/spotter-routing)"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OPEN_METEO_GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"


class GeocodingError(Exception):
    """Raised when an origin or destination cannot be resolved."""


def geocode_place(query: str) -> dict[str, Any]:
    """Resolve a free-text place string into {label, lat, lon}."""
    cleaned = query.strip()
    if not cleaned:
        raise GeocodingError("Location query cannot be empty.")

    cache_key = "geocode:single:" + hashlib.sha256(cleaned.lower().encode("utf-8")).hexdigest()[:20]
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    results = search_places(cleaned, limit=1)
    if not results:
        raise GeocodingError(f"Could not find location: '{cleaned}'. Try adding city and state.")

    place = results[0]
    cache.set(cache_key, place, timeout=86400)
    return place


def search_places(query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Search for matching places for autocomplete and resolution."""
    cleaned = query.strip()
    if len(cleaned) < 2:
        return []

    cache_key = "geocode:search:" + hashlib.sha256(f"{cleaned.lower()}:{limit}".encode("utf-8")).hexdigest()[:20]
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    results: list[dict[str, Any]] = []

    try:
        resp = requests.get(
            NOMINATIM_URL,
            params={
                "q": cleaned,
                "format": "jsonv2",
                "limit": limit,
                "addressdetails": 1,
                "countrycodes": "us,ca,mx",
            },
            headers={"User-Agent": USER_AGENT},
            timeout=8,
        )
        if resp.ok:
            data = resp.json()
            for item in data:
                results.append(
                    {
                        "label": _format_nominatim_label(item),
                        "full_name": item.get("display_name", cleaned),
                        "lat": float(item["lat"]),
                        "lon": float(item["lon"]),
                    }
                )
    except requests.RequestException:
        pass

    # Retry globally without countrycodes if North America search returned nothing
    if not results:
        try:
            resp = requests.get(
                NOMINATIM_URL,
                params={"q": cleaned, "format": "jsonv2", "limit": limit, "addressdetails": 1},
                headers={"User-Agent": USER_AGENT},
                timeout=8,
            )
            if resp.ok:
                for item in resp.json():
                    results.append(
                        {
                            "label": _format_nominatim_label(item),
                            "full_name": item.get("display_name", cleaned),
                            "lat": float(item["lat"]),
                            "lon": float(item["lon"]),
                        }
                    )
        except requests.RequestException:
            pass

    # Fallback to Open-Meteo Geocoding API
    if not results:
        try:
            resp = requests.get(
                OPEN_METEO_GEO_URL,
                params={"name": cleaned, "count": limit, "language": "en", "format": "json"},
                timeout=8,
            )
            if resp.ok:
                for item in resp.json().get("results") or []:
                    parts = [item.get("name"), item.get("admin1"), item.get("country_code")]
                    label = ", ".join(p for p in parts if p)
                    results.append(
                        {
                            "label": label,
                            "full_name": label,
                            "lat": float(item["latitude"]),
                            "lon": float(item["longitude"]),
                        }
                    )
        except requests.RequestException:
            pass

    if results:
        cache.set(cache_key, results, timeout=86400)
    return results


def _format_nominatim_label(item: dict[str, Any]) -> str:
    addr = item.get("address") or {}
    city = (
        addr.get("city")
        or addr.get("town")
        or addr.get("village")
        or addr.get("county")
        or item.get("name")
    )
    state = addr.get("state")
    country = addr.get("country_code", "").upper()
    parts = [p for p in (city, state, country) if p]
    if parts:
        return ", ".join(parts)
    return item.get("display_name", "Unknown location")
