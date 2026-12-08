"""Builders shared by the provider, service and API tests. No network anywhere."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from itertools import pairwise
from typing import Any

import httpx

from core.http import HttpClient
from modules.routing.types import RawRoute
from modules.shared.geo import LatLon, destination, haversine_mi
from modules.weather.sampling import HourlySeries


def encode_polyline(points: Sequence[LatLon], precision: int = 6) -> str:
    """Google's polyline encoding: the inverse of ``geo.decode_polyline``."""
    factor = 10**precision
    out: list[str] = []
    prev_lat = prev_lon = 0
    for p in points:
        lat, lon = round(p.lat * factor), round(p.lon * factor)
        for delta in (lat - prev_lat, lon - prev_lon):
            value = ~(delta << 1) if delta < 0 else delta << 1
            while value >= 0x20:
                out.append(chr((0x20 | (value & 0x1F)) + 63))
                value >>= 5
            out.append(chr(value + 63))
        prev_lat, prev_lon = lat, lon
    return "".join(out)


def line(start: LatLon, bearing: float, miles: float, steps: int) -> list[LatLon]:
    """A straight line of ``steps`` equal segments."""
    return [destination(start, bearing, miles * i / steps) for i in range(steps + 1)]


def raw_route(
    points: Sequence[LatLon], mph: float = 60.0, via: str = "I 1", provider: str = "fake"
) -> RawRoute:
    seconds = tuple(haversine_mi(a, b) / mph * 3600 for a, b in pairwise(points))
    return RawRoute(tuple(points), seconds, via, provider)


def client_for(
    handler: Callable[[httpx.Request], httpx.Response], provider: str = "Fake"
) -> HttpClient:
    return HttpClient(
        provider,
        "https://example.test",
        timeout_s=1.0,
        user_agent="tests",
        retries=0,
        transport=httpx.MockTransport(handler),
        sleep=lambda _s: None,
    )


def calm_series(start_unix: int, hours: int, **overrides: float) -> HourlySeries:
    """A forecast with the same values every hour (calm unless overridden)."""
    values: dict[str, Any] = {
        "wind": 5.0, "gust": 9.0, "rain": 0.0, "snow": 0.0, "temp": 50.0, "code": 0,
    } | overrides  # fmt: skip
    return HourlySeries(
        start_unix=start_unix,
        wind_mph=[values["wind"]] * hours,
        gust_mph=[values["gust"]] * hours,
        rain_in=[values["rain"]] * hours,
        snow_in=[values["snow"]] * hours,
        temp_f=[values["temp"]] * hours,
        weather_code=[int(values["code"])] * hours,
    )
