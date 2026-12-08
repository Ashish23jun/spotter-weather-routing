from django.urls import include, path, re_path
from drf_spectacular.views import SpectacularAPIView

from core.views import api_not_found, health, spa_index
from modules.geocoding.views import GeocodeView, ReverseGeocodeView
from modules.trips.views import HeatmapView, PlanView

api_v1 = [
    path("health/", health, name="health"),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("geocode/", GeocodeView.as_view(), name="geocode"),
    path("reverse-geocode/", ReverseGeocodeView.as_view(), name="reverse-geocode"),
    path("plan/", PlanView.as_view(), name="plan"),
    path("heatmap/", HeatmapView.as_view(), name="heatmap"),
]

urlpatterns = [
    path("api/v1/", include(api_v1)),
    re_path(r"^api/", api_not_found, name="api-not-found"),
    re_path(r"^(?!api/|static/).*$", spa_index, name="spa"),
]
