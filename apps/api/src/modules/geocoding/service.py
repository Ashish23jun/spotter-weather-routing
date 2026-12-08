"""Geocoding with a primary provider, a fallback, caching and a circuit breaker."""

from __future__ import annotations

import logging

from core import cache
from core.exceptions import ApiError
from core.http import UpstreamRejectedError, UpstreamTimeoutError, UpstreamUnavailableError
from modules.geocoding.types import Geocoder, Place

logger = logging.getLogger("api.geocoding")

CACHE_TTL_S = 24 * 3600
EMPTY_CACHE_TTL_S = 5 * 60
CIRCUIT_OPEN_S = 5 * 60
MIN_QUERY_LEN = 2
MAX_QUERY_LEN = 200


def normalize(query: str) -> str:
    return " ".join(query.split()).strip()


class GeocodingService:
    def __init__(self, primary: Geocoder, fallback: Geocoder | None = None) -> None:
        self.primary = primary
        self.fallback = fallback

    def _circuit_key(self, provider: Geocoder) -> str:
        return cache.make_key("geocode-circuit", provider.name)

    def _try(
        self, provider: Geocoder, query: str, limit: int, *, breaker: bool
    ) -> list[Place] | None:
        """Results, or ``None`` if the provider failed.

        With ``breaker``, a failure also skips the provider for :data:`CIRCUIT_OPEN_S`, so a dead
        primary costs one timeout per window instead of one per keystroke. The fallback never
        trips: it is the last resort.
        """
        if breaker and cache.flag(self._circuit_key(provider)):
            return None
        try:
            return provider.search(query, limit)
        except (UpstreamUnavailableError, UpstreamTimeoutError, UpstreamRejectedError) as exc:
            logger.warning("geocoder %s failed: %s", provider.name, exc)
            if breaker and self.fallback is not None:
                cache.set_flag(self._circuit_key(provider), CIRCUIT_OPEN_S)
            return None

    def _search_uncached(self, query: str, limit: int) -> list[Place]:
        primary = self._try(self.primary, query, limit, breaker=True)
        if primary:
            return primary
        fallback = self._try(self.fallback, query, limit, breaker=False) if self.fallback else None
        if fallback:
            return fallback
        if primary is None and fallback is None:
            raise ApiError(
                "UPSTREAM_UNAVAILABLE",
                "Address search is unavailable right now. Please try again shortly.",
                status_code=502,
            )
        return []

    def search(self, query: str, limit: int = 5) -> list[Place]:
        query = normalize(query)[:MAX_QUERY_LEN]
        if len(query) < MIN_QUERY_LEN:
            return []
        key = cache.make_key("geocode", query.lower(), limit)
        cached = cache.get(key)
        if cached is not None:
            return list(cached)
        results = self._search_uncached(query, limit)
        # Cache misses briefly: a miss may only mean the address-capable primary was down.
        cache.put(key, results, CACHE_TTL_S if results else EMPTY_CACHE_TTL_S)
        return results

    def resolve(self, query: str, *, field: str) -> Place:
        """Best match for free text, or a ``LOCATION_NOT_FOUND`` error on ``field``."""
        results = self.search(query, limit=1)
        if not results:
            raise ApiError(
                "LOCATION_NOT_FOUND",
                f"Couldn't find “{normalize(query)}” in the contiguous United States.",
                field=field,
            )
        return results[0]
