"""Open-Meteo geocoding (GeoNames places, no street addresses), worldwide. Keyless; fallback."""

from __future__ import annotations

from typing import Any

from core.http import HttpClient
from modules.geocoding.types import Place
from modules.shared.geo import LatLon, haversine_mi
from modules.shared.places import matches_qualifier, place_label


def split_qualifier(query: str) -> tuple[str, str | None]:
    """'Springfield, IL' → ('Springfield', 'IL'); 'Pune, India' → ('Pune', 'India').

    The API searches names only, so the part after the comma is used to rank results instead.
    """
    if "," in query:
        name, _, rest = query.partition(",")
        qualifier = rest.split(",")[0].strip()
        return name.strip(), qualifier or None
    return query.strip(), None


def _label(r: dict[str, Any]) -> str:
    return place_label(
        r["name"],
        region=r.get("admin1"),
        country_code=r.get("country_code"),
        country=r.get("country"),
    )


def parse(
    payload: dict[str, Any],
    limit: int,
    qualifier: str | None,
    name: str = "",
    near: LatLon | None = None,
) -> list[Place]:
    results = list(payload.get("results", []) or [])
    # The API also matches alternate names, so "Chicago" returns towns like "Willard, OH".
    # When some results contain the typed name, keep only those; otherwise keep the fuzzy
    # matches (they are the best guess for a misspelling).
    wanted = name.strip().casefold()
    named = [r for r in results if wanted and wanted in str(r.get("name", "")).casefold()]
    if named:
        results = named
    if near is not None:
        # Results come by population; nearby places first (stable, so prominence breaks ties).
        results.sort(
            key=lambda r: (
                haversine_mi(near, LatLon(float(r["latitude"]), float(r["longitude"]))) > 300
            )
        )
    if qualifier:
        results.sort(
            key=lambda r: (
                not matches_qualifier(
                    qualifier,
                    region=r.get("admin1"),
                    country=r.get("country"),
                    country_code=r.get("country_code"),
                )
            )
        )
    return [
        Place(label=_label(r), lat=float(r["latitude"]), lon=float(r["longitude"]))
        for r in results[:limit]
    ]


class OpenMeteoGeocoder:
    name = "Open-Meteo geocoding"
    finds_addresses = False  # GeoNames: cities and towns only

    def __init__(self, client: HttpClient) -> None:
        self._client = client

    def search(self, query: str, limit: int, near: LatLon | None = None) -> list[Place]:
        name, qualifier = split_qualifier(query)
        payload = self._client.get_json(
            "/v1/search", {"name": name, "count": max(limit * 3, 10), "language": "en"}
        )
        return parse(payload, limit, qualifier, name, near)
