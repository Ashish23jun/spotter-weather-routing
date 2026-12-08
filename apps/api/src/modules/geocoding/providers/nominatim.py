"""Nominatim (OpenStreetMap) reverse geocoding: names a point when Photon can't. Keyless.

Its usage policy allows at most one request per second from an application identified by its
User-Agent, so calls from this process are spaced at least a second apart, and every answer is
cached by the service (design doc §7.3).
"""

from __future__ import annotations

import threading
import time
from typing import Any

from core.http import HttpClient
from modules.geocoding.types import Place
from modules.shared.geo import LatLon
from modules.shared.places import place_label

MIN_INTERVAL_S = 1.0
# Street level: "W Madison St, Chicago, IL" says where a tapped point is better than the city.
ZOOM_STREET = 16


def label(payload: dict[str, Any]) -> str:
    address: dict[str, Any] = payload.get("address") or {}
    city = (
        address.get("city")
        or address.get("town")
        or address.get("village")
        or address.get("hamlet")
        or address.get("municipality")
        or address.get("county")
    )
    return place_label(
        address.get("road"),
        city=city,
        region=address.get("state"),
        country_code=(address.get("country_code") or "").upper() or None,
        country=address.get("country"),
    )


class NominatimReverseGeocoder:
    name = "Nominatim"

    def __init__(self, client: HttpClient, min_interval_s: float = MIN_INTERVAL_S) -> None:
        self._client = client
        self._min_interval_s = min_interval_s
        self._lock = threading.Lock()
        self._last_call = -min_interval_s

    def _wait_turn(self) -> None:
        with self._lock:
            wait = self._last_call + self._min_interval_s - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.monotonic()

    def reverse(self, point: LatLon) -> Place | None:
        self._wait_turn()
        payload = self._client.get_json(
            "/reverse",
            {
                "lat": round(point.lat, 6),
                "lon": round(point.lon, 6),
                "format": "jsonv2",
                "zoom": ZOOM_STREET,
                "accept-language": "en",
            },
        )
        if "error" in payload:  # "Unable to geocode": the open sea, for example
            return None
        text = label(payload)
        return Place(text, point.lat, point.lon) if text else None
