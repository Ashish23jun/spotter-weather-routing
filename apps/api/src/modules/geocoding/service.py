"""Geocoding through providers in order, with caching and circuit breakers (design doc §7.2)."""

from __future__ import annotations

import logging
from collections.abc import Sequence

from core import cache
from core.exceptions import ApiError
from core.http import UpstreamRejectedError, UpstreamTimeoutError, UpstreamUnavailableError
from modules.geocoding.types import Geocoder, Place, ReverseGeocoder, SearchResult
from modules.shared.geo import LatLon

logger = logging.getLogger("api.geocoding")

CACHE_TTL_S = 24 * 3600
EMPTY_CACHE_TTL_S = 5 * 60
CIRCUIT_OPEN_S = 5 * 60
MIN_QUERY_LEN = 2
MAX_QUERY_LEN = 200
REVERSE_CACHE_TTL_S = 24 * 3600


def coordinates_label(point: LatLon) -> str:
    """What to call a point no geocoder could name (the open sea, a provider outage)."""
    ns = "N" if point.lat >= 0 else "S"
    ew = "E" if point.lon >= 0 else "W"
    return f"{abs(point.lat):.4f}° {ns}, {abs(point.lon):.4f}° {ew}"


def _near_key(near: LatLon | None) -> tuple[float, float] | None:
    # Whole degrees (~100 km): close enough for "nearby first", and nearby users share a cache.
    return (round(near.lat), round(near.lon)) if near is not None else None


def normalize(query: str) -> str:
    return " ".join(query.split()).strip()


class GeocodingService:
    """Search asks each geocoder in turn until one finds something: Photon, then Geoapify when
    a key is set, then Open-Meteo for cities and towns (D-19)."""

    def __init__(
        self, *geocoders: Geocoder, reverse_geocoders: Sequence[ReverseGeocoder] = ()
    ) -> None:
        if not geocoders:
            raise ValueError("GeocodingService needs at least one geocoder.")
        self.geocoders = geocoders
        self.reverse_geocoders = tuple(reverse_geocoders)

    def _circuit_key(self, provider: Geocoder | ReverseGeocoder) -> str:
        return cache.make_key("geocode-circuit", provider.name)

    def _try(
        self, provider: Geocoder, query: str, limit: int, near: LatLon | None, *, breaker: bool
    ) -> list[Place] | None:
        """Results, or ``None`` if the provider failed.

        With ``breaker``, a failure also skips the provider for :data:`CIRCUIT_OPEN_S`, so a dead
        provider costs one timeout per window instead of one per keystroke. The last provider
        never trips: it is the last resort.
        """
        if breaker and cache.flag(self._circuit_key(provider)):
            return None
        try:
            return provider.search(query, limit, near)
        except (UpstreamUnavailableError, UpstreamTimeoutError, UpstreamRejectedError) as exc:
            logger.warning("geocoder %s failed: %s", provider.name, exc)
            if breaker:
                cache.set_flag(self._circuit_key(provider), CIRCUIT_OPEN_S)
            return None

    def _search_uncached(self, query: str, limit: int, near: LatLon | None) -> SearchResult:
        answered = False
        addresses_searched = False
        last = len(self.geocoders) - 1
        for i, provider in enumerate(self.geocoders):
            if addresses_searched and provider.finds_addresses:
                continue  # one street search that found nothing is enough (saves the quota)
            places = self._try(provider, query, limit, near, breaker=i < last)
            if places is None:
                continue
            answered = True
            addresses_searched = addresses_searched or provider.finds_addresses
            if places:
                return SearchResult(places, limited=not addresses_searched)
        if not answered:
            raise ApiError(
                "UPSTREAM_UNAVAILABLE",
                "Address search is unavailable right now. Please try again shortly.",
                status_code=502,
            )
        return SearchResult([], limited=not addresses_searched)

    def search_result(self, query: str, limit: int = 5, near: LatLon | None = None) -> SearchResult:
        """Places for ``query``, and whether streets were searched at all (``limited``)."""
        query = normalize(query)[:MAX_QUERY_LEN]
        if len(query) < MIN_QUERY_LEN:
            return SearchResult([])
        key = cache.make_key("geocode", query.lower(), limit, _near_key(near))
        cached = cache.get(key)
        if isinstance(cached, SearchResult):
            return cached
        result = self._search_uncached(query, limit, near)
        # Cache misses and city-only answers briefly: the street search may be back soon.
        full = bool(result.places) and not result.limited
        cache.put(key, result, CACHE_TTL_S if full else EMPTY_CACHE_TTL_S)
        return result

    def search(self, query: str, limit: int = 5, near: LatLon | None = None) -> list[Place]:
        return self.search_result(query, limit, near).places

    def resolve(self, query: str, *, field: str) -> Place:
        """Best match for free text, or a ``LOCATION_NOT_FOUND`` error on ``field``."""
        results = self.search(query, limit=1)
        if not results:
            raise ApiError(
                "LOCATION_NOT_FOUND",
                f"Couldn't find “{normalize(query)}”. Try adding the city, region or country.",
                field=field,
            )
        return results[0]

    def reverse(self, point: LatLon) -> Place:
        """A name for ``point`` (a tap on the map, the user's location). Never fails: when no
        provider can name it, the label is the coordinates, so the trip can still be planned."""
        key = cache.make_key("reverse", round(point.lat, 4), round(point.lon, 4))
        cached = cache.get(key)
        if isinstance(cached, Place):
            return cached
        found: Place | None = None
        failed = False
        for provider in self.reverse_geocoders:  # in order; each has its own breaker
            if cache.flag(self._circuit_key(provider)):
                failed = True
                continue
            try:
                found = provider.reverse(point)
            except (UpstreamUnavailableError, UpstreamTimeoutError, UpstreamRejectedError) as exc:
                logger.warning("reverse geocoder %s failed: %s", provider.name, exc)
                cache.set_flag(self._circuit_key(provider), CIRCUIT_OPEN_S)
                failed = True
                continue
            if found is not None:
                break
        place = found or Place(coordinates_label(point), point.lat, point.lon)
        if found or not failed:  # a name may exist once the failed provider is back
            cache.put(key, place, REVERSE_CACHE_TTL_S)
        return place
