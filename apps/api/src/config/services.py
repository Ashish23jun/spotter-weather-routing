"""Composition root: builds each service once from settings (design doc §11.5).

Views call these factories instead of constructing providers, so tests can swap in fakes by
patching one function, and production shares one connection pool per provider.
"""

from __future__ import annotations

from functools import cache

from django.conf import settings

from core.http import HttpClient
from modules.geocoding.providers.geoapify import GeoapifyGeocoder
from modules.geocoding.providers.nominatim import NominatimReverseGeocoder
from modules.geocoding.providers.open_meteo import OpenMeteoGeocoder
from modules.geocoding.providers.photon import PhotonGeocoder
from modules.geocoding.service import GeocodingService
from modules.geocoding.types import Geocoder
from modules.routing.providers.osrm import OsrmProvider
from modules.routing.providers.valhalla import ValhallaProvider
from modules.routing.service import RoutingService
from modules.trips.service import TripService, TruckConfig
from modules.weather.providers.open_meteo import OpenMeteoForecast
from modules.weather.service import WeatherService

ROUTING_TIMEOUT_S = 15.0
WEATHER_TIMEOUT_S = 10.0
# Weather is all-or-nothing (D-8), and a plan is not per keystroke: ride out a few seconds of
# 5xx at Open-Meteo (seen live: 503s that cleared within a minute) rather than fail the plan.
# Waits of about 1, 2 and 4 s (±50% jitter): up to ~10 s more before giving up.
WEATHER_RETRIES = 3
WEATHER_BACKOFF_S = 1.0
PHOTON_TIMEOUT_S = 2.5  # primary geocoder: fail fast to the fallback
GEOCODING_TIMEOUT_S = 5.0
GEOAPIFY_TIMEOUT_S = 3.0  # answers in well under a second; per keystroke, so fail fast too


def _client(
    provider: str, url_key: str, timeout_s: float, retries: int = 2, backoff_s: float = 0.3
) -> HttpClient:
    return HttpClient(
        provider,
        settings.PROVIDERS[url_key],
        timeout_s=timeout_s,
        user_agent=settings.PROVIDERS["USER_AGENT"],
        retries=retries,
        backoff_s=backoff_s,
    )


@cache
def geocoding_service() -> GeocodingService:
    photon = PhotonGeocoder(_client("Photon", "PHOTON_URL", PHOTON_TIMEOUT_S, retries=0))
    open_meteo = OpenMeteoGeocoder(
        _client("Open-Meteo geocoding", "OPEN_METEO_GEOCODING_URL", GEOCODING_TIMEOUT_S)
    )
    search: list[Geocoder] = [photon, open_meteo]
    if settings.PROVIDERS["GEOAPIFY_API_KEY"]:
        # With a key, Geoapify goes first: it answers in about a second, while the public
        # Photon has had long outages, each costing a search its 2.5 s timeout (D-19).
        geoapify = _client("Geoapify", "GEOAPIFY_URL", GEOAPIFY_TIMEOUT_S, retries=0)
        search.insert(0, GeoapifyGeocoder(geoapify, settings.PROVIDERS["GEOAPIFY_API_KEY"]))
    return GeocodingService(
        *search,
        reverse_geocoders=(
            photon,
            NominatimReverseGeocoder(
                _client("Nominatim", "NOMINATIM_URL", GEOCODING_TIMEOUT_S, retries=0)
            ),
        ),
    )


@cache
def routing_service() -> RoutingService:
    return RoutingService(
        ValhallaProvider(_client("Valhalla", "VALHALLA_URL", ROUTING_TIMEOUT_S)),
        OsrmProvider(_client("OSRM", "OSRM_URL", ROUTING_TIMEOUT_S)),
    )


@cache
def weather_service() -> WeatherService:
    return WeatherService(
        OpenMeteoForecast(
            _client(
                "Open-Meteo",
                "OPEN_METEO_URL",
                WEATHER_TIMEOUT_S,
                retries=WEATHER_RETRIES,
                backoff_s=WEATHER_BACKOFF_S,
            ),
            api_key=settings.PROVIDERS["OPEN_METEO_API_KEY"],
        )
    )


@cache
def trip_service() -> TripService:
    return TripService(
        geocoding_service(),
        routing_service(),
        weather_service(),
        TruckConfig(
            tare_lb=settings.TRUCK["TARE_LB"],
            max_mph=settings.TRUCK["MAX_MPH"],
            max_trip_mi=settings.LIMITS["MAX_TRIP_MI"],
            heatmap_max_nodes=settings.LIMITS["HEATMAP_MAX_NODES"],
            weather_max_points=settings.LIMITS["WEATHER_MAX_POINTS"],
        ),
    )
