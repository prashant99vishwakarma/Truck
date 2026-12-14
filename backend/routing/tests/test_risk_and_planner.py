"""Unit and integration tests for weather risk rules, geometry sampling, and API endpoints."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from django.test import Client

from routing.services.geometry import (
    build_corridor_grid,
    sample_route_checkpoints,
)
from routing.services.risk import (
    classify_rain,
    classify_snow,
    classify_wind,
    evaluate_checkpoint_risk,
    rank_routes,
    summarize_route_risk,
)


def test_wind_thresholds():
    assert classify_wind(0) == "Low"
    assert classify_wind(24.9) == "Low"
    assert classify_wind(25.0) == "Moderate"
    assert classify_wind(34.9) == "Moderate"
    assert classify_wind(35.0) == "High"
    assert classify_wind(44.9) == "High"
    assert classify_wind(45.0) == "Severe"
    assert classify_wind(54.9) == "Severe"
    assert classify_wind(55.0) == "No Travel"
    assert classify_wind(72.0) == "No Travel"


def test_rain_thresholds():
    assert classify_rain(0.0) == "Low"
    assert classify_rain(0.09) == "Low"
    assert classify_rain(0.10) == "Moderate"
    assert classify_rain(0.24) == "Moderate"
    assert classify_rain(0.25) == "High"
    assert classify_rain(0.49) == "High"
    assert classify_rain(0.50) == "Severe"
    assert classify_rain(1.00) == "Severe"
    assert classify_rain(1.01) == "No Travel"


def test_snow_thresholds():
    assert classify_snow(0.0) == "Low"
    assert classify_snow(0.49) == "Low"
    assert classify_snow(0.5) == "Moderate"
    assert classify_snow(0.99) == "Moderate"
    assert classify_snow(1.0) == "High"
    assert classify_snow(1.99) == "High"
    assert classify_snow(2.0) == "Severe"
    assert classify_snow(3.0) == "Severe"
    assert classify_snow(3.01) == "No Travel"


def test_load_weight_escalation_rules():
    # >=55 mph -> No Travel for ANY load (even empty truck)
    r_any = evaluate_checkpoint_risk(55.0, 0.0, 0.0, load_weight_lb=0)
    assert r_any.level == "No Travel"

    # 45-54 mph: <=30,000 lb stays Severe, >30,000 lb escalates to No Travel
    r_mid_ok = evaluate_checkpoint_risk(48.0, 0.0, 0.0, load_weight_lb=30000)
    assert r_mid_ok.level == "Severe"
    assert r_mid_ok.load_rule_applied is None

    r_mid_heavy = evaluate_checkpoint_risk(48.0, 0.0, 0.0, load_weight_lb=30001)
    assert r_mid_heavy.level == "No Travel"
    assert r_mid_heavy.load_rule_applied is not None

    # 35-44 mph: <=40,000 lb stays High, >40,000 lb escalates to Severe
    r_high_ok = evaluate_checkpoint_risk(40.0, 0.0, 0.0, load_weight_lb=40000)
    assert r_high_ok.level == "High"
    assert r_high_ok.load_rule_applied is None

    r_high_heavy = evaluate_checkpoint_risk(40.0, 0.0, 0.0, load_weight_lb=40001)
    assert r_high_heavy.level == "Severe"
    assert r_high_heavy.load_rule_applied is not None


def test_route_recommendation_ranking_priority():
    routes = [
        {
            "id": "r-high-severe",
            "summary": {
                "no_travel_miles": 0.0,
                "severe_miles": 25.0,
                "high_miles": 0.0,
                "average_risk_score": 1.3,
                "duration_minutes": 300.0,
            },
        },
        {
            "id": "r-fewer-severe-more-high",
            "summary": {
                "no_travel_miles": 0.0,
                "severe_miles": 0.0,
                "high_miles": 50.0,
                "average_risk_score": 1.8,
                "duration_minutes": 420.0,
            },
        },
        {
            "id": "r-best",
            "summary": {
                "no_travel_miles": 0.0,
                "severe_miles": 0.0,
                "high_miles": 25.0,
                "average_risk_score": 1.4,
                "duration_minutes": 390.0,
            },
        },
        {
            "id": "r-no-travel",
            "summary": {
                "no_travel_miles": 10.0,
                "severe_miles": 0.0,
                "high_miles": 0.0,
                "average_risk_score": 1.1,
                "duration_minutes": 250.0,
            },
        },
    ]

    ranked = rank_routes(routes)
    assert [r["id"] for r in ranked] == [
        "r-best",
        "r-fewer-severe-more-high",
        "r-high-severe",
        "r-no-travel",
    ]
    assert ranked[0]["is_recommended"] is True
    assert ranked[1]["is_recommended"] is False


def test_checkpoint_sampling_and_eta_progression():
    # ~110-mile segment in Illinois
    coords = [[-87.6298, 41.8781], [-89.0940, 42.2711], [-89.6501, 40.6936]]
    dep = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)

    cps, total_miles = sample_route_checkpoints(
        coordinates=coords,
        total_duration_seconds=7200.0,
        departure_dt=dep,
        interval_miles=25,
    )

    assert total_miles > 100
    assert cps[0]["mile_marker"] == 0.0
    assert cps[-1]["is_destination"] is True
    assert abs(sum(cp["segment_miles"] for cp in cps) - total_miles) < 0.25

    etas = [datetime.fromisoformat(cp["eta_iso"]) for cp in cps]
    assert etas == sorted(etas)
    assert etas[0] == dep
    assert etas[-1] == dep + timedelta(seconds=7200.0)

    grid = build_corridor_grid([coords], max_points=30)
    assert 5 <= len(grid) <= 30


def test_summarize_route_risk_counts_miles():
    checkpoints = [
        {
            "segment_miles": 25.0,
            "risk": {"level": "Low", "score": 1, "load_rule_applied": None},
        },
        {
            "segment_miles": 25.0,
            "risk": {"level": "Severe", "score": 4, "load_rule_applied": "escalated"},
        },
        {
            "segment_miles": 50.0,
            "risk": {"level": "High", "score": 3, "load_rule_applied": None},
        },
    ]
    summary = summarize_route_risk(checkpoints, total_distance_miles=100.0, duration_minutes=95.0)
    assert summary["low_miles"] == 25.0
    assert summary["severe_miles"] == 25.0
    assert summary["high_miles"] == 50.0
    assert summary["load_rule_triggers"] == 1
    assert summary["average_risk_score"] == pytest.approx(2.75, rel=1e-3)


@pytest.mark.django_db
def test_plan_routes_api_integration_mocked():
    client = Client()

    fake_origin = {"label": "Chicago, IL", "lat": 41.8781, "lon": -87.6298}
    fake_dest = {"label": "St. Louis, MO", "lat": 38.6270, "lon": -90.1994}

    def make_route(idx, offset_lon, dur_s, highway):
        return {
            "id": f"route-{idx}",
            "name": f"Route {idx}",
            "label": f"Route {idx} · {highway}",
            "highway_summary": highway,
            "base_color": "#0ea5e9",
            "coordinates": [
                [-87.6298, 41.8781],
                [-89.0 + offset_lon, 40.1],
                [-90.1994, 38.6270],
            ],
            "legs": [],
            "distance_miles": 295.0,
            "duration_seconds": dur_s,
        }

    fake_routes = [
        make_route(1, 0.0, 16000.0, "I-55 S"),
        make_route(2, 0.8, 17500.0, "I-57 S"),
        make_route(3, -0.7, 18200.0, "US-67 S"),
    ]

    dep = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
    times = [dep + timedelta(hours=h) for h in range(72)]

    def fake_weather(points, departure_dt, max_horizon_hours=96):
        # Make route 1 experience 42 mph wind (escalates to Severe under 45k lb load)
        # while route 2 stays calm (12 mph wind).
        series_list = []
        for lat, lon in points:
            wind_val = 42.0 if abs(lon - (-89.0)) < 0.35 and 39.5 < lat < 41.0 else 12.0
            series_list.append(
                {
                    "times": times,
                    "wind_mph": [wind_val] * len(times),
                    "gusts_mph": [wind_val + 8.0] * len(times),
                    "rain_in_hr": [0.02] * len(times),
                    "snow_in_hr": [0.0] * len(times),
                    "temp_f": [38.0] * len(times),
                    "weather_code": [3] * len(times),
                }
            )
        return series_list

    with (
        patch("routing.services.planner.geocode_place", side_effect=[fake_origin, fake_dest]),
        patch("routing.services.planner.fetch_three_routes", return_value=fake_routes),
        patch("routing.services.planner.fetch_weather_forecasts", side_effect=fake_weather),
    ):
        resp = client.post(
            "/api/routes/plan/",
            data={
                "origin": "Chicago, IL",
                "destination": "St. Louis, MO",
                "departure_time": "2026-12-10T12:00:00Z",
                "load_weight_lb": 45000,
                "interval_miles": 25,
            },
            content_type="application/json",
        )

    assert resp.status_code == 200
    body = resp.json()
    assert len(body["routes"]) == 3
    assert body["heatmap"]["hours"] == 48
    assert len(body["heatmap"]["frames"]) == 49
    # Route 2 has 0 Severe miles whereas Route 1 has Severe miles due to 42 mph + 45,000 lb rule
    assert body["recommended_route_id"] == "route-2"


def test_plan_routes_validation_rejects_bad_interval():
    client = Client()
    resp = client.post(
        "/api/routes/plan/",
        data={
            "origin": "Chicago, IL",
            "destination": "Denver, CO",
            "departure_time": "2026-12-10T12:00:00Z",
            "load_weight_lb": 20000,
            "interval_miles": 15,
        },
        content_type="application/json",
    )
    assert resp.status_code == 400
