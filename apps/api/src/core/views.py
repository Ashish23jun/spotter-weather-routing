"""Cross-cutting endpoints: health check and the single-page-app shell."""

from __future__ import annotations

from django.conf import settings
from django.http import FileResponse, HttpRequest, JsonResponse
from django.http.response import HttpResponseBase
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response

from core.static import SHELL_CACHE_CONTROL


@extend_schema(
    operation_id="health",
    responses=inline_serializer("Health", {"status": serializers.CharField()}),
)
@api_view(["GET"])
def health(_request: Request) -> Response:
    # In the running app HealthCheckMiddleware answers this path first, with the same body;
    # this view documents it in the OpenAPI schema (the docstring below is its description).
    """Liveness check. Never calls upstream providers (design doc §7.5)."""
    return Response({"status": "ok"})


def api_not_found(request: HttpRequest) -> JsonResponse:
    """Unknown /api/* paths get the standard JSON error envelope, never HTML."""
    return JsonResponse(
        {"error": {"code": "NOT_FOUND", "message": f"No API endpoint at {request.path}."}},
        status=404,
    )


def spa_index(_request: HttpRequest) -> HttpResponseBase:
    """Serve the built React app for any non-API path (client-side routing)."""
    index = settings.WEB_DIST_DIR / "index.html"
    if not index.is_file():
        return JsonResponse(
            {"detail": "Frontend not built. Run `make build` or use the Vite dev server."},
            status=404,
        )
    response = FileResponse(index.open("rb"), content_type="text/html")
    response["Cache-Control"] = SHELL_CACHE_CONTROL
    return response
