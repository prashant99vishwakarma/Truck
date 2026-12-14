"""Routing API client using OSRM to generate 3 distinct truck route options."""

from __future__ import annotations

import math
from typing import Any

import requests
from django.core.cache import cache

from .geometry import METERS_PER_MILE, haversine_miles

OSRM_BASE_URL = "https://router.project-osrm.org/route/v1/driving"


class RoutingError(Exception):
    """Raised when candidate driving routes cannot be generated."""


def fetch_three_routes(
    origin: dict[str, Any],
    destination: dict[str, Any],
) -> list[dict[str, Any]]:
    """Fetch up to 3 distinct driving routes between origin and destination."""
    o_lat, o_lon = float(origin["lat"]), float(origin["lon"])
    d_lat, d_lon = float(destination["lat"]), float(destination["lon"])

    cache_key = f"routes:osrm:{o_lat:.4f},{o_lon:.4f}:{d_lat:.4f},{d_lon:.4f}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    raw_routes = _query_osrm([(o_lon, o_lat), (d_lon, d_lat)], alternatives=3)
    candidates: list[dict[str, Any]] = []
    for r in raw_routes:
        _add_if_distinct(candidates, _normalize_osrm_route(r))

    # If OSRM returned fewer than 3 alternatives, probe lateral via-waypoints
    # to uncover realistic alternative highway corridors.
    if len(candidates) < 3:
        direct_miles = max(1.0, haversine_miles(o_lat, o_lon, d_lat, d_lon))
        mid_lat = 0.5 * (o_lat + d_lat)
        mid_lon = 0.5 * (o_lon + d_lon)
        cos_lat = max(0.2, math.cos(math.radians(mid_lat)))

        dx = (d_lon - o_lon) * cos_lat
        dy = d_lat - o_lat
        norm = math.hypot(dx, dy) or 1.0
        px, py = -dy / norm, dx / norm  # perpendicular unit vector

        span_deg = math.hypot(dx, dy)
        for sign in (1.0, -1.0, 1.0, -1.0):
            if len(candidates) >= 3:
                break
            frac = 0.16 if len(candidates) == 1 else 0.28
            via_lat = mid_lat + sign * py * span_deg * frac
            via_lon = mid_lon + sign * (px / cos_lat) * span_deg * frac
            via_routes = _query_osrm(
                [(o_lon, o_lat), (via_lon, via_lat), (d_lon, d_lat)],
                alternatives=1,
            )
            for vr in via_routes:
                norm_route = _normalize_osrm_route(vr)
                # Reject excessive detours (>1.85x shortest route or >1.95x direct)
                base_dist = candidates[0]["distance_miles"] if candidates else direct_miles
                if norm_route["distance_miles"] <= max(base_dist * 1.65, direct_miles * 1.9):
                    _add_if_distinct(candidates, norm_route)
                    if len(candidates) >= 3:
                        break

    if not candidates:
        raise RoutingError("Unable to find drivable routes between the selected locations.")

    # Assign human-readable route IDs and highway names
    colors = ["#0ea5e9", "#8b5cf6", "#f59e0b"]
    for idx, route in enumerate(candidates[:3]):
        route["id"] = f"route-{idx + 1}"
        route["name"] = f"Route {idx + 1}"
        if route.get("highway_summary"):
            route["label"] = f"Route {idx + 1} · {route['highway_summary']}"
        else:
            route["label"] = f"Route {idx + 1}"
        route["base_color"] = colors[idx % len(colors)]

    final_routes = candidates[:3]
    cache.set(cache_key, final_routes, timeout=1800)
    return final_routes


def _query_osrm(
    waypoints_lon_lat: list[tuple[float, float]],
    alternatives: int = 3,
) -> list[dict[str, Any]]:
    coords_str = ";".join(f"{lon:.5f},{lat:.5f}" for lon, lat in waypoints_lon_lat)
    url = f"{OSRM_BASE_URL}/{coords_str}"
    params = {
        "alternatives": "3" if alternatives > 1 else "false",
        "steps": "true",
        "geometries": "geojson",
        "overview": "full",
    }
    try:
        resp = requests.get(url, params=params, timeout=12)
        if not resp.ok:
            return []
        payload = resp.json()
        if payload.get("code") != "Ok":
            return []
        return payload.get("routes") or []
    except requests.RequestException:
        return []


def _normalize_osrm_route(osrm_route: dict[str, Any]) -> dict[str, Any]:
    geometry = osrm_route.get("geometry") or {}
    coordinates = geometry.get("coordinates") or []
    legs = osrm_route.get("legs") or []
    summaries = [leg.get("summary", "").strip() for leg in legs if leg.get("summary")]
    highway_summary = " → ".join(s for s in summaries if s)
    if len(highway_summary) > 48:
        highway_summary = highway_summary[:45].rstrip() + "..."

    distance_miles = float(osrm_route.get("distance", 0.0)) / METERS_PER_MILE
    duration_seconds = float(osrm_route.get("duration", 0.0))

    return {
        "coordinates": coordinates,
        "legs": legs,
        "distance_miles": round(distance_miles, 2),
        "duration_seconds": duration_seconds,
        "highway_summary": highway_summary,
    }


def _add_if_distinct(existing: list[dict[str, Any]], candidate: dict[str, Any]) -> None:
    coords = candidate.get("coordinates") or []
    if len(coords) < 2:
        return

    cand_samples = _sample_signature(coords)
    for other in existing:
        other_samples = _sample_signature(other["coordinates"])
        # Average point-to-point separation across 5 internal fraction markers
        diffs = [
            haversine_miles(a[1], a[0], b[1], b[0])
            for a, b in zip(cand_samples, other_samples)
        ]
        max_sep = max(diffs) if diffs else 0.0
        dist_diff = abs(candidate["distance_miles"] - other["distance_miles"])
        if max_sep < 4.5 and dist_diff < 5.0:
            return

    existing.append(candidate)


def _sample_signature(coords: list[list[float]]) -> list[list[float]]:
    n = len(coords)
    fractions = (0.2, 0.35, 0.5, 0.65, 0.8)
    return [coords[min(n - 1, int(f * (n - 1)))] for f in fractions]
