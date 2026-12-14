"""Geospatial utilities for polyline sampling, ETA interpolation, and corridor grids."""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Any

EARTH_RADIUS_MILES = 3958.7613
METERS_PER_MILE = 1609.344


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return great-circle distance in statute miles between two WGS84 coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    return 2.0 * EARTH_RADIUS_MILES * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def cumulative_distances_miles(coordinates: list[list[float]]) -> list[float]:
    """Return cumulative distance in miles for each [lon, lat] vertex in a polyline."""
    if not coordinates:
        return []
    distances = [0.0]
    for i in range(1, len(coordinates)):
        lon1, lat1 = coordinates[i - 1][0], coordinates[i - 1][1]
        lon2, lat2 = coordinates[i][0], coordinates[i][1]
        distances.append(distances[-1] + haversine_miles(lat1, lon1, lat2, lon2))
    return distances


def interpolate_point_at_mile(
    coordinates: list[list[float]],
    cum_miles: list[float],
    target_mile: float,
) -> tuple[float, float]:
    """Return (lat, lon) interpolated along coordinates at target_mile."""
    if target_mile <= 0.0:
        return float(coordinates[0][1]), float(coordinates[0][0])
    total = cum_miles[-1]
    if target_mile >= total:
        return float(coordinates[-1][1]), float(coordinates[-1][0])

    # Binary search for the segment containing target_mile
    lo, hi = 0, len(cum_miles) - 1
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if cum_miles[mid] <= target_mile:
            lo = mid
        else:
            hi = mid

    seg_start = cum_miles[lo]
    seg_end = cum_miles[hi]
    seg_len = seg_end - seg_start
    t = (target_mile - seg_start) / seg_len if seg_len > 1e-9 else 0.0

    lon1, lat1 = coordinates[lo][0], coordinates[lo][1]
    lon2, lat2 = coordinates[hi][0], coordinates[hi][1]
    lat = lat1 + t * (lat2 - lat1)
    lon = lon1 + t * (lon2 - lon1)
    return float(lat), float(lon)


def _build_step_time_profile(
    legs: list[dict[str, Any]] | None,
    total_miles: float,
    total_duration_seconds: float,
) -> list[tuple[float, float]]:
    """Build [(cum_miles, cum_seconds)] from OSRM legs/steps when available."""
    if not legs or total_miles <= 0:
        return [(0.0, 0.0), (total_miles, total_duration_seconds)]

    profile: list[tuple[float, float]] = [(0.0, 0.0)]
    raw_dist_m = 0.0
    raw_dur_s = 0.0
    for leg in legs:
        steps = leg.get("steps") or []
        if not steps:
            raw_dist_m += float(leg.get("distance", 0.0))
            raw_dur_s += float(leg.get("duration", 0.0))
            profile.append((raw_dist_m / METERS_PER_MILE, raw_dur_s))
            continue
        for step in steps:
            raw_dist_m += float(step.get("distance", 0.0))
            raw_dur_s += float(step.get("duration", 0.0))
            profile.append((raw_dist_m / METERS_PER_MILE, raw_dur_s))

    if len(profile) < 2 or profile[-1][0] <= 0:
        return [(0.0, 0.0), (total_miles, total_duration_seconds)]

    # Normalize step distances/durations so endpoints match polyline total_miles and total_duration_seconds
    step_total_miles = profile[-1][0]
    step_total_dur = profile[-1][1] or total_duration_seconds
    dist_scale = total_miles / step_total_miles if step_total_miles > 0 else 1.0
    dur_scale = total_duration_seconds / step_total_dur if step_total_dur > 0 else 1.0

    return [(d * dist_scale, t * dur_scale) for d, t in profile]


def _interpolate_elapsed_seconds(
    profile: list[tuple[float, float]],
    target_mile: float,
) -> float:
    if target_mile <= profile[0][0]:
        return profile[0][1]
    if target_mile >= profile[-1][0]:
        return profile[-1][1]

    lo, hi = 0, len(profile) - 1
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if profile[mid][0] <= target_mile:
            lo = mid
        else:
            hi = mid

    d0, t0 = profile[lo]
    d1, t1 = profile[hi]
    frac = (target_mile - d0) / (d1 - d0) if (d1 - d0) > 1e-9 else 0.0
    return t0 + frac * (t1 - t0)


def sample_route_checkpoints(
    coordinates: list[list[float]],
    total_duration_seconds: float,
    departure_dt: datetime,
    interval_miles: int,
    legs: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], float]:
    """Sample checkpoints along a route every interval_miles and compute ETAs.

    Returns (checkpoints, total_miles).
    Each checkpoint has: index, mile_marker, segment_miles, lat, lon, eta_iso, elapsed_hours.
    """
    if len(coordinates) < 2:
        raise ValueError("Route geometry must contain at least 2 coordinates.")

    cum_miles = cumulative_distances_miles(coordinates)
    total_miles = cum_miles[-1]
    step = float(interval_miles)

    sample_miles: list[float] = [0.0]
    current = step
    while current < total_miles - 0.5:
        sample_miles.append(current)
        current += step
    if total_miles > 0.0:
        sample_miles.append(total_miles)

    time_profile = _build_step_time_profile(legs, total_miles, total_duration_seconds)

    checkpoints: list[dict[str, Any]] = []
    n = len(sample_miles)
    for idx, mile in enumerate(sample_miles):
        lat, lon = interpolate_point_at_mile(coordinates, cum_miles, mile)
        elapsed_s = _interpolate_elapsed_seconds(time_profile, mile)
        eta_dt = departure_dt + timedelta(seconds=elapsed_s)

        # Midpoint Voronoi segment length so sum(segment_miles) == total_miles
        left_bound = 0.0 if idx == 0 else 0.5 * (sample_miles[idx - 1] + mile)
        right_bound = total_miles if idx == n - 1 else 0.5 * (mile + sample_miles[idx + 1])
        segment_miles = max(0.0, right_bound - left_bound)

        checkpoints.append(
            {
                "index": idx,
                "mile_marker": round(mile, 1),
                "segment_miles": round(segment_miles, 2),
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "eta_iso": eta_dt.isoformat(),
                "elapsed_hours": round(elapsed_s / 3600.0, 2),
                "is_origin": idx == 0,
                "is_destination": idx == n - 1,
            }
        )

    return checkpoints, total_miles


def build_corridor_grid(
    route_polylines: list[list[list[float]]],
    max_points: int = 54,
) -> list[tuple[float, float]]:
    """Build a well-distributed corridor sample grid around all candidate routes."""
    if not route_polylines:
        return []

    # Estimate corridor span to scale lateral buffer and minimum spacing
    all_coords = [pt for poly in route_polylines for pt in poly]
    lats = [c[1] for c in all_coords]
    lons = [c[0] for c in all_coords]
    diag_miles = haversine_miles(min(lats), min(lons), max(lats), max(lons))

    lateral_miles = max(14.0, min(42.0, diag_miles * 0.08))
    min_spacing_miles = max(10.0, min(45.0, diag_miles * 0.065))

    candidates: list[tuple[float, float]] = []
    samples_per_route = 14

    for poly in route_polylines:
        cum = cumulative_distances_miles(poly)
        total = cum[-1]
        if total <= 0:
            continue
        for i in range(samples_per_route):
            frac = i / (samples_per_route - 1)
            m = frac * total
            lat, lon = interpolate_point_at_mile(poly, cum, m)
            candidates.append((lat, lon))

            # Estimate local tangent vector to offset laterally
            m_ahead = min(total, m + max(1.0, total * 0.03))
            m_behind = max(0.0, m - max(1.0, total * 0.03))
            lat_a, lon_a = interpolate_point_at_mile(poly, cum, m_ahead)
            lat_b, lon_b = interpolate_point_at_mile(poly, cum, m_behind)

            cos_lat = max(0.2, math.cos(math.radians(lat)))
            dx = (lon_a - lon_b) * cos_lat
            dy = lat_a - lat_b
            norm = math.hypot(dx, dy)
            if norm > 1e-6:
                # Perpendicular unit vector in scaled degree space
                px, py = -dy / norm, dx / norm
                deg_lat_per_mile = 1.0 / 69.0
                for sign in (-1.0, 1.0):
                    off_lat = lat + sign * py * lateral_miles * deg_lat_per_mile
                    off_lon = lon + sign * (px / cos_lat) * lateral_miles * deg_lat_per_mile
                    candidates.append((off_lat, off_lon))

    # Greedy spatial deduplication to keep points evenly distributed
    selected: list[tuple[float, float]] = []
    for lat, lon in candidates:
        if all(haversine_miles(lat, lon, s_lat, s_lon) >= min_spacing_miles for s_lat, s_lon in selected):
            selected.append((round(lat, 4), round(lon, 4)))
            if len(selected) >= max_points:
                break

    return selected
