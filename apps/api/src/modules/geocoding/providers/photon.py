"""Photon (komoot) geocoder: addresses and places from OpenStreetMap, worldwide. Keyless."""

from __future__ import annotations

from typing import Any

from core.http import HttpClient
from modules.geocoding.types import Place
from modules.shared.geo import LatLon
from modules.shared.places import place_label

# Location bias (design doc §12.2): `zoom` sets how wide "nearby" is (6 ≈ a few hundred km) and
# the scale how much a place's prominence still counts, so "Chicago" typed in London is still
# Chicago, IL, while "Springfield" there means the nearby one.
BIAS_ZOOM = 6
BIAS_SCALE = 0.5


def _label(props: dict[str, Any]) -> str:
    street = props.get("street")
    if props.get("housenumber") and street:
        first = f"{props['housenumber']} {street}"
    else:
        first = props.get("name") or street or ""
    return place_label(
        first,
        city=props.get("city") or props.get("county"),
        region=props.get("state"),
        country_code=props.get("countrycode"),
        country=props.get("country"),
    )


def parse(payload: dict[str, Any], limit: int) -> list[Place]:
    places: list[Place] = []
    seen: set[str] = set()
    for feature in payload.get("features", []):
        props = feature.get("properties", {})
        coords = feature.get("geometry", {}).get("coordinates")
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
    finds_addresses = True

    def __init__(self, client: HttpClient) -> None:
        self._client = client

    def search(self, query: str, limit: int, near: LatLon | None = None) -> list[Place]:
        params: dict[str, Any] = {"q": query, "limit": limit * 2, "lang": "en"}
        if near is not None:
            params |= {
                "lat": round(near.lat, 2),
                "lon": round(near.lon, 2),
                "zoom": BIAS_ZOOM,
                "location_bias_scale": BIAS_SCALE,
            }
        return parse(self._client.get_json("/api/", params), limit)

    def reverse(self, point: LatLon) -> Place | None:
        payload = self._client.get_json(
            "/reverse", {"lat": round(point.lat, 6), "lon": round(point.lon, 6), "lang": "en"}
        )
        found = parse(payload, 1)
        # Keep the exact point the user chose; the label names what is there.
        return Place(found[0].label, point.lat, point.lon) if found else None
