"""Geocoder parsing, US filtering, fallback and the circuit breaker (design doc §7.2)."""

from __future__ import annotations

from dataclasses import dataclass, field

import pytest

from core.exceptions import ApiError
from core.http import UpstreamTimeoutError
from modules.geocoding.providers import open_meteo, photon
from modules.geocoding.service import GeocodingService
from modules.geocoding.types import Place


def _feature(**props: object) -> dict[str, object]:
    return {
        "geometry": {"coordinates": [-96.8, 32.78]},
        "properties": {"countrycode": "US", **props},
    }


def test_photon_keeps_contiguous_us_and_builds_labels() -> None:
    payload = {
        "features": [
            _feature(name="Dallas", state="Texas"),
            _feature(name="Honolulu", state="Hawaii"),
            {**_feature(name="Toronto", state="Ontario"), "properties": {"countrycode": "CA"}},
            _feature(housenumber="1600", street="Main St", city="Dallas", state="Texas"),
            _feature(name="Dallas", state="Texas"),  # duplicate label
        ]
    }
    places = photon.parse(payload, limit=5)
    assert [p.label for p in places] == ["Dallas, TX", "1600 Main St, Dallas, TX"]
    assert places[0].lat == 32.78
    assert places[0].lon == -96.8


def test_photon_respects_limit() -> None:
    payload = {"features": [_feature(name=f"Town {i}", state="Ohio") for i in range(10)]}
    assert len(photon.parse(payload, limit=3)) == 3


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Springfield, IL", ("Springfield", "Illinois")),
        ("Springfield, Illinois", ("Springfield", "Illinois")),
        ("Springfield", ("Springfield", None)),
        ("Main St, Springfield", ("Main St, Springfield", None)),
    ],
)
def test_open_meteo_splits_a_trailing_state(query: str, expected: tuple[str, str | None]) -> None:
    assert open_meteo.split_state(query) == expected


def _om(name: str, state: str = "Illinois") -> dict[str, object]:
    return {"name": name, "admin1": state, "country_code": "US", "latitude": 1.0, "longitude": 2.0}


def test_open_meteo_drops_alternate_name_matches_when_real_ones_exist() -> None:
    payload = {"results": [_om("Chicago"), _om("Willard", "Ohio"), _om("New Chicago", "Indiana")]}
    places = open_meteo.parse(payload, limit=5, wanted_state=None, name="chicago")
    assert [p.label for p in places] == ["Chicago, IL", "New Chicago, IN"]


def test_open_meteo_keeps_fuzzy_matches_for_misspellings() -> None:
    payload = {"results": [_om("Chicago")]}
    places = open_meteo.parse(payload, limit=5, wanted_state=None, name="Chicgo")
    assert [p.label for p in places] == ["Chicago, IL"]


def test_open_meteo_prefers_the_requested_state() -> None:
    def result(state: str) -> dict[str, object]:
        return {"name": "Springfield", "admin1": state, "country_code": "US",
                "latitude": 1.0, "longitude": 2.0}  # fmt: skip

    payload = {"results": [result("Missouri"), result("Alaska"), result("Illinois")]}
    places = open_meteo.parse(payload, limit=5, wanted_state="Illinois")
    assert [p.label for p in places] == ["Springfield, IL", "Springfield, MO"]


@dataclass
class FakeGeocoder:
    name: str
    result: list[Place] | Exception
    calls: int = 0
    queries: list[str] = field(default_factory=list)

    def search(self, query: str, limit: int) -> list[Place]:
        self.calls += 1
        self.queries.append(query)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result[:limit]


DALLAS = Place("Dallas, TX", 32.78, -96.8)
AUSTIN = Place("Austin, TX", 30.27, -97.74)


def test_primary_results_win() -> None:
    primary, fallback = FakeGeocoder("p", [DALLAS]), FakeGeocoder("f", [AUSTIN])
    assert GeocodingService(primary, fallback).search("dallas") == [DALLAS]
    assert fallback.calls == 0


def test_empty_primary_falls_back() -> None:
    primary, fallback = FakeGeocoder("p", []), FakeGeocoder("f", [AUSTIN])
    assert GeocodingService(primary, fallback).search("austin") == [AUSTIN]


def test_failing_primary_is_skipped_for_a_while() -> None:
    primary = FakeGeocoder("p", UpstreamTimeoutError("Photon"))
    fallback = FakeGeocoder("f", [AUSTIN])
    service = GeocodingService(primary, fallback)
    assert service.search("austin") == [AUSTIN]
    assert service.search("dallas") == [AUSTIN]
    assert primary.calls == 1  # breaker open: the second query never waited on it


def test_both_failing_is_upstream_unavailable() -> None:
    service = GeocodingService(
        FakeGeocoder("p", UpstreamTimeoutError("Photon")),
        FakeGeocoder("f", UpstreamTimeoutError("Open-Meteo")),
    )
    with pytest.raises(ApiError) as info:
        service.search("dallas")
    assert info.value.code == "UPSTREAM_UNAVAILABLE"


def test_fallback_never_trips_the_breaker() -> None:
    primary = FakeGeocoder("p", UpstreamTimeoutError("Photon"))
    fallback = FakeGeocoder("f", UpstreamTimeoutError("Open-Meteo"))
    service = GeocodingService(primary, fallback)
    for query in ("one", "two"):
        with pytest.raises(ApiError):
            service.search(query)
    assert fallback.calls == 2


def test_searches_are_cached_and_normalised() -> None:
    primary = FakeGeocoder("p", [DALLAS])
    service = GeocodingService(primary)
    service.search("  Dallas,   TX ")
    service.search("dallas, tx")
    assert primary.calls == 1


def test_short_queries_return_nothing_without_a_call() -> None:
    primary = FakeGeocoder("p", [DALLAS])
    assert GeocodingService(primary).search(" d ") == []
    assert primary.calls == 0


def test_resolve_raises_location_not_found_on_the_field() -> None:
    service = GeocodingService(FakeGeocoder("p", []))
    with pytest.raises(ApiError) as info:
        service.resolve("Springfeld", field="destination")
    assert info.value.code == "LOCATION_NOT_FOUND"
    assert info.value.field == "destination"
