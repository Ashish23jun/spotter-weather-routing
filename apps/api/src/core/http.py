"""One HTTP client for every upstream provider (design doc §7.2).

* explicit timeouts per provider;
* up to ``retries`` retries on connection errors and 5xx, with exponential backoff + jitter;
* 429 is retried only when ``Retry-After`` is short; otherwise it fails at once as
  ``503 UPSTREAM_RATE_LIMITED`` (free tiers limit per minute, so quick retries only add load);
* other 4xx responses are *not* retried: they raise :class:`UpstreamRejectedError` so the
  provider adapter can translate them (e.g. "no route" or "outside forecast range");
* exhausted retries become ``502 UPSTREAM_UNAVAILABLE`` or ``504 UPSTREAM_TIMEOUT``.
"""

from __future__ import annotations

import logging
import random
import re
import time
from collections.abc import Callable, Mapping
from typing import Any

import httpx
from rest_framework import status

from core.exceptions import ApiError

logger = logging.getLogger("api.upstream")

RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})

# Coordinates in a path (OSRM puts the trip's ends there): logged to 0.1° only (design doc §7.5).
_PRECISE_NUMBER = re.compile(r"-?\d+\.\d{2,}")


def redact(path: str) -> str:
    """The path with every coordinate-like number rounded to one decimal (about 11 km)."""
    return _PRECISE_NUMBER.sub(lambda m: f"{float(m.group()):.1f}", path)


MAX_RETRY_AFTER_S = 2.0


class UpstreamUnavailableError(ApiError):
    def __init__(self, provider: str, detail: str = "") -> None:
        suffix = f" ({detail})" if detail else ""
        super().__init__(
            "UPSTREAM_UNAVAILABLE",
            f"The {provider} service is unavailable right now{suffix}. Please try again shortly.",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )
        self.provider = provider


class UpstreamRateLimitedError(UpstreamUnavailableError):
    """The provider's usage limit was hit. Still an "unavailable" error, so fallbacks apply."""

    def __init__(self, provider: str, retry_after_s: int = 60) -> None:
        super().__init__(provider)
        self.code = "UPSTREAM_RATE_LIMITED"
        self.message = (
            f"The free {provider} service is at its usage limit. "
            f"Please try again in about {retry_after_s} seconds."
        )
        self.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        self.retry_after_s = retry_after_s


class UpstreamTimeoutError(ApiError):
    def __init__(self, provider: str) -> None:
        super().__init__(
            "UPSTREAM_TIMEOUT",
            f"The {provider} service took too long to respond. Please try again.",
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
        )
        self.provider = provider


class UpstreamRejectedError(Exception):
    """A non-retryable 4xx answer. ``body`` is parsed JSON when possible, else text."""

    def __init__(self, provider: str, status_code: int, body: Any) -> None:
        super().__init__(f"{provider} rejected the request with HTTP {status_code}: {body!r}")
        self.provider = provider
        self.status_code = status_code
        self.body = body


def _body(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        return response.text[:500]


class HttpClient:
    def __init__(
        self,
        provider: str,
        base_url: str,
        *,
        timeout_s: float,
        user_agent: str,
        retries: int = 2,
        backoff_s: float = 0.3,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.provider = provider
        self.retries = retries
        self.backoff_s = backoff_s
        self._sleep = sleep
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            timeout=httpx.Timeout(timeout_s, connect=min(5.0, timeout_s)),
            headers={"User-Agent": user_agent, "Accept": "application/json"},
            transport=transport,
            follow_redirects=True,
        )

    def get_json(self, path: str, params: Mapping[str, Any] | None = None) -> Any:
        return self._request("GET", path, params=params)

    def post_json(self, path: str, payload: Mapping[str, Any]) -> Any:
        return self._request("POST", path, json=payload)

    @staticmethod
    def _retry_after(response: httpx.Response | None) -> float | None:
        value = response.headers.get("Retry-After") if response is not None else None
        try:
            return max(0.0, float(value)) if value else None
        except ValueError:
            return None  # an HTTP date: treat as unknown

    def _delay(self, attempt: int, response: httpx.Response | None) -> float:
        retry_after = self._retry_after(response)
        if retry_after is not None:
            return min(retry_after, MAX_RETRY_AFTER_S)
        return float(self.backoff_s * (2**attempt) * (0.5 + random.random()))  # jitter

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        last_error: str = ""
        timed_out = False
        for attempt in range(self.retries + 1):
            started = time.perf_counter()
            response: httpx.Response | None = None
            try:
                response = self._client.request(method, path, **kwargs)
            except httpx.TimeoutException:
                timed_out, last_error = True, "timeout"
            except httpx.TransportError as exc:
                timed_out, last_error = False, type(exc).__name__
            else:
                elapsed_ms = (time.perf_counter() - started) * 1000
                logger.info(
                    "provider=%s method=%s path=%s status=%s ms=%.0f attempt=%d",
                    self.provider, method, redact(path), response.status_code, elapsed_ms, attempt,
                )  # fmt: skip
                if response.is_success:
                    try:
                        return response.json()
                    except ValueError as exc:
                        raise UpstreamUnavailableError(self.provider, "invalid JSON") from exc
                if response.status_code not in RETRYABLE_STATUS:
                    raise UpstreamRejectedError(
                        self.provider, response.status_code, _body(response)
                    )
                timed_out, last_error = False, f"HTTP {response.status_code}"
                if response.status_code == 429:
                    retry_after = self._retry_after(response)
                    if retry_after is None or retry_after > MAX_RETRY_AFTER_S:
                        logger.warning("provider=%s rate limited", self.provider)
                        raise UpstreamRateLimitedError(
                            self.provider, max(1, round(retry_after or 60))
                        )
            if attempt < self.retries:
                self._sleep(self._delay(attempt, response))

        logger.warning(
            "provider=%s gave up after %d attempts: %s", self.provider, self.retries + 1, last_error
        )
        if timed_out:
            raise UpstreamTimeoutError(self.provider)
        if last_error == "HTTP 429":
            raise UpstreamRateLimitedError(self.provider)
        raise UpstreamUnavailableError(self.provider, last_error)
