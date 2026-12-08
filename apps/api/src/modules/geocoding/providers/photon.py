"""Photon (komoot) geocoder: addresses and places from OpenStreetMap. Keyless, fair use."""

from __future__ import annotations

from typing import Any

from core.http import HttpClient
from modules.geocoding.types import Place
from modules.shared.us import CONUS_BOUNDS, is_contiguous_state, state_abbreviation

_BBOX = (
    f"{CONUS_BOUNDS['min_lon']},{CONUS_BOUNDS['min_lat']},"
    f"{CONUS_BOUNDS['max_lon']},{CONUS_BOUNDS['max_lat']}"
)


def _label(props: dict[str, Any]) -> str:
    name = props.get("name")
    street = props.get("street")
    if props.get("housenumber") and street:
        first = f"{props['housenumber']} {street}"
    else:
        first = name or street or ""
    city = props.get("city") or props.get("county")
    state = state_abbreviation(props.get("state")) or props.get("state")
    parts = [first]
    if city and city != first:
        parts.append(city)
    if state and state != first:
        parts.append(state)
    return ", ".join(p for p in parts if p)


def parse(payload: dict[str, Any], limit: int) -> list[Place]:
    places: list[Place] = []
    seen: set[str] = set()
    for feature in payload.get("features", []):
        props = feature.get("properties", {})
        coords = feature.get("geometry", {}).get("coordinates")
        if props.get("countrycode") != "US" or not is_contiguous_state(props.get("state")):
            continue
        if not coords or len(coords) != 2:
            continue
        label = _label(props)
        if not label or label in seen:
            continue
        seen.add(label)
        places.append(Place(label=label, lat=float(coords[1]), lon=float(coords[0])))
        if len(places) == limit:
            break
    return places


class PhotonGeocoder:
    name = "Photon"

    def __init__(self, client: HttpClient) -> None:
        self._client = client

    def search(self, query: str, limit: int) -> list[Place]:
        payload = self._client.get_json(
            "/api/", {"q": query, "limit": limit * 3, "lang": "en", "bbox": _BBOX}
        )
        return parse(payload, limit)
