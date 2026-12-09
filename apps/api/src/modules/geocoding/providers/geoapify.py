"""Geoapify address autocomplete: streets, addresses and places from OpenStreetMap, worldwide.

The second geocoder, used while Photon is failing (design doc §7.2, D-19). It needs a free key
(``GEOAPIFY_API_KEY``) and is left out without one. The key travels as a query parameter, which
the HTTP client never logs.
"""

from __future__ import annotations

from typing import Any

from core.http import HttpClient
from modules.geocoding.types import Place
from modules.shared.geo import LatLon
from modules.shared.places import place_label


def _label(r: dict[str, Any]) -> str:
    street = r.get("street")
    if r.get("housenumber") and street:
        first = f"{r['housenumber']} {street}"
    else:
        first = r.get("name") or street or r.get("address_line1") or ""
    return place_label(
        first,
        city=r.get("city") or r.get("county"),
        region=r.get("state"),
        country_code=r.get("country_code"),
        country=r.get("country"),
    )


def parse(payload: dict[str, Any], limit: int) -> list[Place]:
    places: list[Place] = []
    seen: set[str] = set()
    for r in payload.get("results", []) or []:
        if r.get("lat") is None or r.get("lon") is None:
            continue
        label = _label(r)
        # A long street comes back once per segment; one entry per street and town is enough.
        if not label or label in seen:
            continue
        seen.add(label)
        places.append(Place(label=label, lat=float(r["lat"]), lon=float(r["lon"])))
        if len(places) == limit:
            break
    return places


class GeoapifyGeocoder:
    name = "Geoapify"
    finds_addresses = True

    def __init__(self, client: HttpClient, api_key: str) -> None:
        self._client = client
        self._api_key = api_key

    def search(self, query: str, limit: int, near: LatLon | None = None) -> list[Place]:
        params: dict[str, Any] = {
            "text": query,
            "limit": min(limit * 2, 20),  # room for the duplicates parse() drops
            "lang": "en",
            "format": "json",
            "apiKey": self._api_key,
        }
        if near is not None:
            # A bias, not a filter: nearby first, well-known places elsewhere still match.
            params["bias"] = f"proximity:{round(near.lon, 2)},{round(near.lat, 2)}"
        return parse(self._client.get_json("/v1/geocode/autocomplete", params), limit)
