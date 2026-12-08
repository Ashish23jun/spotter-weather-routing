"""One error envelope for the whole API (design doc §10.4).

Every error response has the shape::

    {"error": {"code": "SOME_CODE", "message": "Human readable.", "field": "optional"}}
"""

from __future__ import annotations

from typing import Any

from rest_framework import status
from rest_framework.exceptions import APIException, Throttled, ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler


class ApiError(Exception):
    """A domain or upstream error with a stable, documented error code."""

    status_code: int = status.HTTP_422_UNPROCESSABLE_ENTITY

    def __init__(
        self,
        code: str,
        message: str,
        *,
        field: str | None = None,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.field = field
        if status_code is not None:
            self.status_code = status_code


def _envelope(code: str, message: str, field: str | None = None, **extra: Any) -> dict[str, Any]:
    body: dict[str, Any] = {"code": code, "message": message}
    if field:
        body["field"] = field
    body.update(extra)
    return {"error": body}


def _first_message(detail: Any) -> str:
    if isinstance(detail, list) and detail:
        return _first_message(detail[0])
    if isinstance(detail, dict) and detail:
        return _first_message(next(iter(detail.values())))
    return str(detail)


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    if isinstance(exc, ApiError):
        response = Response(_envelope(exc.code, exc.message, exc.field), status=exc.status_code)
        retry_after = getattr(exc, "retry_after_s", None)
        if retry_after:
            response["Retry-After"] = str(retry_after)
        return response

    if isinstance(exc, ValidationError):
        detail = exc.detail
        fields = (
            {str(key): _first_message(value) for key, value in detail.items()}
            if isinstance(detail, dict)
            else {}
        )
        first_field = next(iter(fields), None)
        message = fields[first_field] if first_field else _first_message(detail)
        return Response(
            _envelope("VALIDATION_ERROR", message, first_field, fields=fields),
            status=status.HTTP_400_BAD_REQUEST,
        )

    if isinstance(exc, Throttled):
        seconds = getattr(exc, "wait", None)
        wait = f" Try again in {int(seconds)} s." if seconds else ""
        return Response(
            _envelope("RATE_LIMITED", f"Too many requests.{wait}"),
            status=status.HTTP_429_TOO_MANY_REQUESTS,
        )

    fallback = exception_handler(exc, context)
    if fallback is not None and isinstance(exc, APIException):
        code = str(exc.get_codes()).upper() if isinstance(exc.get_codes(), str) else "ERROR"
        fallback.data = _envelope(code, _first_message(exc.detail))
    return fallback
