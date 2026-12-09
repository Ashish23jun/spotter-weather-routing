"""Health probes, and a request id + timing log line for every API request."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable

from django.http import HttpRequest, HttpResponse, JsonResponse

logger = logging.getLogger("api.request")

HEALTH_PATH = "/api/v1/health/"


class HealthCheckMiddleware:
    """Answer liveness probes before any host or HTTPS checks (design doc §18).

    A load balancer's probe may name the container by its internal address, which is not in
    ALLOWED_HOSTS, and arrive over plain HTTP. Such a probe would get a 400 or a redirect, and
    the platform would restart a healthy app. The probe reads nothing from the request.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if request.path == HEALTH_PATH and request.method in ("GET", "HEAD"):
            return JsonResponse({"status": "ok"})
        return self.get_response(request)


class RequestContextMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        started = time.perf_counter()
        response = self.get_response(request)
        response["X-Request-ID"] = request_id
        if request.path.startswith("/api/"):
            logger.info(
                "request_id=%s method=%s path=%s status=%s ms=%.0f",
                request_id,
                request.method,
                request.path,
                response.status_code,
                (time.perf_counter() - started) * 1000,
            )
        return response
