"""Open-Meteo geocoding (GeoNames places, no street addresses). Keyless; used as fallback."""

from __future__ import annotations

from typing import Any

from core.http import HttpClient
from modules.geocoding.types import Place
from modules.shared.us import is_contiguous_state, state_abbreviation, state_from_token


def split_state(query: str) -> tuple[str, str | None]:
    """'Springfield, IL' → ('Springfield', 'Illinois'); text without a state is unchanged."""
    if "," in query:
        name, _, rest = query.partition(",")
        state = state_from_token(rest.split(",")[0])
        if state:
            return name.strip(), state
    return query.strip(), None


def parse(
    payload: dict[str, Any], limit: int, wanted_state: str | None, name: str = ""
) -> list[Place]:
    results = [
        r
        for r in payload.get("results", []) or []
        if r.get("country_code") == "US" and is_contiguous_state(r.get("admin1"))
    ]
    # The API also matches alternate names, so "Chicago" returns towns like "Willard, OH".
    # When some results contain the typed name, keep only those; otherwise keep the fuzzy
    # matches (they are the best guess for a misspelling).
    wanted = name.strip().casefold()
    named = [r for r in results if wanted and wanted in str(r.get("name", "")).casefold()]
    if named:
        results = named
    if wanted_state:
        results.sort(key=lambda r: r.get("admin1") != wanted_state)  # stable: keeps rank order
    places = []
    for r in results[:limit]:
        abbr = state_abbreviation(r.get("admin1"))
        places.append(
            Place(label=f"{r['name']}, {abbr}", lat=float(r["latitude"]), lon=float(r["longitude"]))
        )
    return places


class OpenMeteoGeocoder:
    name = "Open-Meteo geocoding"

    def __init__(self, client: HttpClient) -> None:
        self._client = client

    def search(self, query: str, limit: int) -> list[Place]:
        name, state = split_state(query)
        payload = self._client.get_json(
            "/v1/search",
            {"name": name, "count": max(limit * 3, 10), "language": "en", "countryCode": "US"},
        )
        return parse(payload, limit, state, name)
