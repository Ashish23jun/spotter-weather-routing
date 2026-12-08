from django.urls import include, path, re_path
from drf_spectacular.views import SpectacularAPIView

from core.views import api_not_found, health, spa_index

api_v1 = [
    path("health/", health, name="health"),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
]

urlpatterns = [
    path("api/v1/", include(api_v1)),
    re_path(r"^api/", api_not_found, name="api-not-found"),
    re_path(r"^(?!api/|static/).*$", spa_index, name="spa"),
]
