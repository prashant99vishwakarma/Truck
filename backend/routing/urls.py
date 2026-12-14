"""URL routes for the routing API."""

from django.urls import path

from .views import GeocodeSearchView, HealthView, PlanRouteView

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("geocode/", GeocodeSearchView.as_view(), name="geocode-search"),
    path("routes/plan/", PlanRouteView.as_view(), name="plan-routes"),
]
