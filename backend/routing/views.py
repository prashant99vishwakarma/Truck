"""REST API views for geocoding and weather-aware truck route planning."""

from __future__ import annotations

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from .services.geocoding import GeocodingError, search_places
from .services.planner import ALLOWED_INTERVALS, plan_weather_aware_routes
from .services.routes_api import RoutingError
from .services.weather_api import WeatherError


class HealthView(APIView):
    def get(self, request: Request) -> Response:
        return Response({"status": "ok", "service": "weather-truck-routing"})


class GeocodeSearchView(APIView):
    def get(self, request: Request) -> Response:
        query = (request.query_params.get("q") or "").strip()
        if len(query) < 2:
            return Response({"results": []})
        results = search_places(query, limit=5)
        return Response({"results": results})


class PlanRouteView(APIView):
    def post(self, request: Request) -> Response:
        data = request.data or {}
        origin = data.get("origin")
        destination = data.get("destination")
        departure_time = data.get("departure_time")
        load_weight_raw = data.get("load_weight_lb")
        interval_raw = data.get("interval_miles", 25)

        if not origin or not destination:
            return Response(
                {"error": "Both origin and destination are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not departure_time:
            return Response(
                {"error": "departure_time is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if load_weight_raw is None:
            return Response(
                {"error": "load_weight_lb is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            load_weight_lb = float(load_weight_raw)
            interval_miles = int(interval_raw)
        except (TypeError, ValueError):
            return Response(
                {"error": "load_weight_lb must be a number and interval_miles must be 10, 25, or 50."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if interval_miles not in ALLOWED_INTERVALS:
            return Response(
                {"error": "interval_miles must be 10, 25, or 50."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            result = plan_weather_aware_routes(
                origin_input=origin,
                destination_input=destination,
                departure_iso=str(departure_time),
                load_weight_lb=load_weight_lb,
                interval_miles=interval_miles,
            )
            return Response(result, status=status.HTTP_200_OK)
        except (GeocodingError, RoutingError, WeatherError, ValueError) as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
