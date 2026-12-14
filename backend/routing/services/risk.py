"""Weather risk classification, load rules, and route recommendation engine."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

RISK_LEVELS = ("Low", "Moderate", "High", "Severe", "No Travel")
RISK_SCORE_BY_LEVEL: dict[str, int] = {
    "Low": 1,
    "Moderate": 2,
    "High": 3,
    "Severe": 4,
    "No Travel": 5,
}
LEVEL_BY_SCORE: dict[int, str] = {score: level for level, score in RISK_SCORE_BY_LEVEL.items()}


@dataclass(frozen=True)
class CheckpointRisk:
    level: str
    score: int
    wind_level: str
    rain_level: str
    snow_level: str
    dominant_factor: str
    load_rule_applied: str | None


def classify_wind(wind_mph: float) -> str:
    """Classify wind speed (mph) according to Spotter risk thresholds."""
    w = max(0.0, float(wind_mph))
    if w >= 55.0:
        return "No Travel"
    if w >= 45.0:
        return "Severe"
    if w >= 35.0:
        return "High"
    if w >= 25.0:
        return "Moderate"
    return "Low"


def classify_rain(rain_in_hr: float) -> str:
    """Classify rainfall rate (in/hr) according to Spotter risk thresholds."""
    r = max(0.0, float(rain_in_hr))
    if r > 1.00:
        return "No Travel"
    if r >= 0.50:
        return "Severe"
    if r >= 0.25:
        return "High"
    if r >= 0.10:
        return "Moderate"
    return "Low"


def classify_snow(snow_in_hr: float) -> str:
    """Classify snowfall rate (in/hr) according to Spotter risk thresholds."""
    s = max(0.0, float(snow_in_hr))
    if s > 3.0:
        return "No Travel"
    if s >= 2.0:
        return "Severe"
    if s >= 1.0:
        return "High"
    if s >= 0.5:
        return "Moderate"
    return "Low"


def apply_load_rules(
    wind_mph: float,
    load_weight_lb: float,
    base_wind_level: str,
) -> tuple[str, str | None]:
    """Escalate wind risk based on truck load weight rules.

    Rules:
    - >=55 mph -> No Travel for any load
    - 45-54 mph + >30,000 lb -> No Travel
    - 35-44 mph + >40,000 lb -> Severe
    """
    w = max(0.0, float(wind_mph))
    load = max(0.0, float(load_weight_lb))

    if w >= 55.0:
        return "No Travel", ">=55 mph wind: No Travel for any load"
    if 45.0 <= w < 55.0 and load > 30000.0:
        return "No Travel", "45-54 mph wind + >30,000 lb load -> No Travel"
    if 35.0 <= w < 45.0 and load > 40000.0:
        return "Severe", "35-44 mph wind + >40,000 lb load -> Severe"
    return base_wind_level, None


def evaluate_checkpoint_risk(
    wind_mph: float,
    rain_in_hr: float,
    snow_in_hr: float,
    load_weight_lb: float,
) -> CheckpointRisk:
    """Compute overall checkpoint risk combining wind, rain, snow, and load rules."""
    base_wind = classify_wind(wind_mph)
    wind_level, load_rule_applied = apply_load_rules(wind_mph, load_weight_lb, base_wind)
    rain_level = classify_rain(rain_in_hr)
    snow_level = classify_snow(snow_in_hr)

    factors = [
        ("Wind", RISK_SCORE_BY_LEVEL[wind_level]),
        ("Rain", RISK_SCORE_BY_LEVEL[rain_level]),
        ("Snow", RISK_SCORE_BY_LEVEL[snow_level]),
    ]
    dominant_factor, max_score = max(factors, key=lambda item: item[1])
    if max_score == 1:
        dominant_factor = "Clear"

    return CheckpointRisk(
        level=LEVEL_BY_SCORE[max_score],
        score=max_score,
        wind_level=wind_level,
        rain_level=rain_level,
        snow_level=snow_level,
        dominant_factor=dominant_factor,
        load_rule_applied=load_rule_applied,
    )


def summarize_route_risk(
    checkpoints: list[dict[str, Any]],
    total_distance_miles: float,
    duration_minutes: float,
) -> dict[str, Any]:
    """Aggregate checkpoint risk metrics and mileage exposure for a route."""
    miles_by_level: dict[str, float] = {level: 0.0 for level in RISK_LEVELS}
    weighted_score_sum = 0.0
    total_segment_miles = 0.0
    load_escalations = 0
    max_score = 1

    for cp in checkpoints:
        seg_miles = float(cp.get("segment_miles", 0.0))
        risk = cp["risk"]
        level = risk["level"]
        score = int(risk["score"])

        miles_by_level[level] += seg_miles
        weighted_score_sum += score * seg_miles
        total_segment_miles += seg_miles
        if risk.get("load_rule_applied"):
            load_escalations += 1
        if score > max_score:
            max_score = score

    avg_risk = (
        weighted_score_sum / total_segment_miles
        if total_segment_miles > 0
        else (
            sum(cp["risk"]["score"] for cp in checkpoints) / len(checkpoints)
            if checkpoints
            else 1.0
        )
    )

    return {
        "total_distance_miles": round(total_distance_miles, 1),
        "duration_minutes": round(duration_minutes, 1),
        "no_travel_miles": round(miles_by_level["No Travel"], 1),
        "severe_miles": round(miles_by_level["Severe"], 1),
        "high_miles": round(miles_by_level["High"], 1),
        "moderate_miles": round(miles_by_level["Moderate"], 1),
        "low_miles": round(miles_by_level["Low"], 1),
        "average_risk_score": round(avg_risk, 3),
        "max_risk_level": LEVEL_BY_SCORE[max_score],
        "max_risk_score": max_score,
        "load_rule_triggers": load_escalations,
        "has_no_travel": miles_by_level["No Travel"] > 0.0,
    }


def rank_routes(routes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rank routes according to Spotter recommendation preference.

    Preference order:
    0. Avoid No Travel miles (impassable / prohibited)
    1. Fewest Severe miles
    2. Fewest High miles
    3. Lowest average risk
    4. Shortest travel times
    """

    def sort_key(route: dict[str, Any]) -> tuple[float, float, float, float, float]:
        s = route["summary"]
        return (
            s["no_travel_miles"],
            s["severe_miles"],
            s["high_miles"],
            s["average_risk_score"],
            s["duration_minutes"],
        )

    ordered = sorted(routes, key=sort_key)
    for idx, route in enumerate(ordered):
        route["rank"] = idx + 1
        route["is_recommended"] = idx == 0
        route["recommendation_reason"] = _build_recommendation_reason(route, ordered)
    return ordered


def _build_recommendation_reason(
    route: dict[str, Any],
    ordered: list[dict[str, Any]],
) -> str:
    s = route["summary"]
    if route["rank"] == 1:
        if s["no_travel_miles"] > 0:
            return (
                f"Best available, but contains {s['no_travel_miles']:.1f} No Travel miles — "
                "delay departure or reduce load weight."
            )
        if s["severe_miles"] == 0 and s["high_miles"] == 0:
            return (
                f"Safest corridor: 0 Severe/High miles, avg risk {s['average_risk_score']:.2f}, "
                f"{_format_duration(s['duration_minutes'])} travel time."
            )
        return (
            f"Recommended: {s['severe_miles']:.1f} Severe mi, {s['high_miles']:.1f} High mi, "
            f"avg risk {s['average_risk_score']:.2f} ({_format_duration(s['duration_minutes'])})."
        )

    best = ordered[0]["summary"]
    reasons: list[str] = []
    if s["no_travel_miles"] > best["no_travel_miles"]:
        reasons.append(f"+{s['no_travel_miles'] - best['no_travel_miles']:.1f} No Travel mi")
    if s["severe_miles"] > best["severe_miles"]:
        reasons.append(f"+{s['severe_miles'] - best['severe_miles']:.1f} Severe mi")
    if s["high_miles"] > best["high_miles"]:
        reasons.append(f"+{s['high_miles'] - best['high_miles']:.1f} High mi")
    if not reasons and s["average_risk_score"] > best["average_risk_score"]:
        reasons.append(f"higher avg risk ({s['average_risk_score']:.2f} vs {best['average_risk_score']:.2f})")
    if not reasons and s["duration_minutes"] > best["duration_minutes"]:
        reasons.append(f"+{s['duration_minutes'] - best['duration_minutes']:.0f} min longer")
    return "Not recommended: " + (", ".join(reasons) if reasons else "ranked lower on tie-breaker")


def _format_duration(minutes: float) -> str:
    total = int(round(minutes))
    hours, mins = divmod(total, 60)
    if hours == 0:
        return f"{mins}m"
    return f"{hours}h {mins:02d}m"
