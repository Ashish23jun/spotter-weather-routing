"""Geocoder parsing, worldwide labels, bias, fallback and the circuit breaker (§7.2)."""

from __future__ import annotations

from dataclasses import dataclass, field

import pytest
from django.core.cache import cache as django_cache
from pytest_django.fixtures import Settings

from core.exceptions import ApiError
from core.http import UpstreamTimeoutError
from modules.geocoding.providers import geoapify, nominatim, open_meteo, photon
from modules.geocoding.service import EMPTY_CACHE_TTL_S, GeocodingService
from modules.geocoding.types import Place, SearchResult
from modules.shared.geo import LatLon


def _feature(**props: object) -> dict[str, object]:
    return {
        "geometry": {"coordinates": [-96.8, 32.78]},
        "properties": {"countrycode": "US", **props},
    }


def test_photon_labels_places_anywhere() -> None:
    payload = {
        "features": [
            _feature(name="Dallas", state="Texas"),
            _feature(name="Honolulu", state="Hawaii"),
            {**_feature(), "properties": {"name": "Toronto", "state": "Ontario",
                                          "countrycode": "CA", "country": "Canada"}},
            _feature(housenumber="1600", street="Main St", city="Dallas", state="Texas"),
            _feature(name="Dallas", state="Texas"),  # duplicate label
            {**_feature(), "properties": {"name": "Delhi", "state": "Delhi",
                                          "countrycode": "IN", "country": "India"}},
        ]
    }  # fmt: skip
    places = photon.parse(payload, limit=10)
    assert [p.label for p in places] == [
        "Dallas, TX",
        "Honolulu, HI",
        "Toronto, Ontario, Canada",
        "1600 Main St, Dallas, TX",
        "Delhi, India",  # the region repeats the name, so it is said once
    ]
    assert places[0].lat == 32.78
    assert places[0].lon == -96.8


def test_photon_respects_limit() -> None:
    payload = {"features": [_feature(name=f"Town {i}", state="Ohio") for i in range(10)]}
    assert len(photon.parse(payload, limit=3)) == 3


@dataclass
class FakeClient:
    payload: dict[str, object]
    calls: list[tuple[str, dict[str, object]]] = field(default_factory=list)

    def get_json(self, path: str, params: dict[str, object]) -> dict[str, object]:
        self.calls.append((path, params))
        return self.payload


def test_photon_biases_towards_a_point_without_restricting_to_it() -> None:
    client = FakeClient({"features": []})
    geocoder = photon.PhotonGeocoder(client)  # type: ignore[arg-type]
    geocoder.search("chicago", 5)
    assert "lat" not in client.calls[0][1]
    assert "bbox" not in client.calls[0][1]
    geocoder.search("chicago", 5, near=LatLon(51.5074, -0.1278))
    params = client.calls[1][1]
    assert (params["lat"], params["lon"]) == (51.51, -0.13)  # rounded: nearby, not exact
    assert params["zoom"] == photon.BIAS_ZOOM


def test_photon_reverse_keeps_the_chosen_point() -> None:
    client = FakeClient({"features": [{
        "geometry": {"coordinates": [77.2, 28.6]},
        "properties": {"name": "New Delhi", "state": "Delhi", "countrycode": "IN",
                       "country": "India"},
    }]})  # fmt: skip
    place = photon.PhotonGeocoder(client).reverse(LatLon(28.6139, 77.209))  # type: ignore[arg-type]
    assert place == Place("New Delhi, Delhi, India", 28.6139, 77.209)
    assert client.calls[0][0] == "/reverse"
    assert photon.PhotonGeocoder(FakeClient({"features": []})).reverse(LatLon(0, 0)) is None  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Springfield, IL", ("Springfield", "IL")),
        ("Pune, India", ("Pune", "India")),
        ("Springfield", ("Springfield", None)),
        ("Main St, Springfield, MO", ("Main St", "Springfield")),
    ],
)
def test_open_meteo_splits_a_qualifier(query: str, expected: tuple[str, str | None]) -> None:
    assert open_meteo.split_qualifier(query) == expected


def _om(
    name: str,
    state: str = "Illinois",
    country_code: str = "US",
    country: str = "United States",
    lat: float = 1.0,
    lon: float = 2.0,
) -> dict[str, object]:
    return {"name": name, "admin1": state, "country_code": country_code, "country": country,
            "latitude": lat, "longitude": lon}  # fmt: skip


def test_open_meteo_drops_alternate_name_matches_when_real_ones_exist() -> None:
    payload = {"results": [_om("Chicago"), _om("Willard", "Ohio"), _om("New Chicago", "Indiana")]}
    places = open_meteo.parse(payload, limit=5, qualifier=None, name="chicago")
    assert [p.label for p in places] == ["Chicago, IL", "New Chicago, IN"]


def test_open_meteo_keeps_fuzzy_matches_for_misspellings() -> None:
    payload = {"results": [_om("Chicago")]}
    places = open_meteo.parse(payload, limit=5, qualifier=None, name="Chicgo")
    assert [p.label for p in places] == ["Chicago, IL"]


def test_open_meteo_labels_places_outside_the_us() -> None:
    payload = {"results": [_om("Pune", "Maharashtra", "IN", "India")]}
    places = open_meteo.parse(payload, limit=5, qualifier=None, name="pune")
    assert [p.label for p in places] == ["Pune, Maharashtra, India"]


@pytest.mark.parametrize(
    ("qualifier", "first"),
    [
        ("Illinois", "Springfield, IL"),
        ("IL", "Springfield, IL"),
        ("MO", "Springfield, MO"),
        ("Australia", "Springfield, Queensland, Australia"),
        ("AU", "Springfield, Queensland, Australia"),
    ],
)
def test_open_meteo_prefers_the_named_region_or_country(qualifier: str, first: str) -> None:
    payload = {"results": [
        _om("Springfield", "Missouri"),
        _om("Springfield", "Queensland", "AU", "Australia"),
        _om("Springfield", "Illinois"),
    ]}  # fmt: skip
    places = open_meteo.parse(payload, limit=5, qualifier=qualifier, name="Springfield")
    assert places[0].label == first


def test_open_meteo_ranks_nearby_places_first() -> None:
    payload = {"results": [
        _om("Springfield", "Missouri", lat=37.2, lon=-93.3),
        _om("Springfield", "Essex", "GB", "United Kingdom", lat=51.75, lon=0.5),
    ]}  # fmt: skip
    near_london = open_meteo.parse(payload, 5, None, "Springfield", near=LatLon(51.5, -0.1))
    assert near_london[0].label == "Springfield, Essex, United Kingdom"
    anywhere = open_meteo.parse(payload, 5, None, "Springfield")
    assert anywhere[0].label == "Springfield, MO"  # the API's own (population) order


@dataclass
class FakeGeocoder:
    name: str
    result: list[Place] | Exception
    finds_addresses: bool = True
    calls: int = 0
    queries: list[str] = field(default_factory=list)

    def search(self, query: str, limit: int, near: LatLon | None = None) -> list[Place]:
        self.calls += 1
        self.queries.append(query)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result[:limit]

    def reverse(self, point: LatLon) -> Place | None:
        self.calls += 1
        if isinstance(self.result, Exception):
            raise self.result
        return Place(self.result[0].label, point.lat, point.lon) if self.result else None


DALLAS = Place("Dallas, TX", 32.78, -96.8)
AUSTIN = Place("Austin, TX", 30.27, -97.74)


def test_primary_results_win() -> None:
    primary, fallback = FakeGeocoder("p", [DALLAS]), FakeGeocoder("f", [AUSTIN])
    assert GeocodingService(primary, fallback).search("dallas") == [DALLAS]
    assert fallback.calls == 0


def test_empty_primary_falls_back_to_cities() -> None:
    primary, cities = FakeGeocoder("p", []), FakeGeocoder("c", [AUSTIN], finds_addresses=False)
    assert GeocodingService(primary, cities).search_result("austin") == SearchResult([AUSTIN])


# --- the search order: Photon, Geoapify (with a key), Open-Meteo cities (D-19) ----------------

MG_ROAD = Place("MG Road, Gurgaon, Haryana, India", 28.48, 77.08)


def test_a_failing_street_search_hands_over_to_the_next_one() -> None:
    photon_ = FakeGeocoder("photon", UpstreamTimeoutError("Photon"))
    geoapify_ = FakeGeocoder("geoapify", [MG_ROAD])
    cities = FakeGeocoder("cities", [AUSTIN], finds_addresses=False)
    service = GeocodingService(photon_, geoapify_, cities)
    assert service.search_result("MG Road") == SearchResult([MG_ROAD], limited=False)
    assert cities.calls == 0
    service.search_result("MG Road, Bengaluru")
    assert photon_.calls == 1  # its breaker is open; the middle provider has one too


def test_one_street_search_that_finds_nothing_is_enough() -> None:
    # Photon answered: asking Geoapify the same thing would only spend its daily quota.
    geoapify_ = FakeGeocoder("geoapify", [MG_ROAD])
    cities = FakeGeocoder("cities", [], finds_addresses=False)
    service = GeocodingService(FakeGeocoder("photon", []), geoapify_, cities)
    assert service.search_result("Xyzzy Road") == SearchResult([], limited=False)
    assert geoapify_.calls == 0
    assert cities.calls == 1


@pytest.mark.parametrize("cities_found", [[AUSTIN], []])
def test_city_only_answers_say_streets_were_not_searched(cities_found: list[Place]) -> None:
    service = GeocodingService(
        FakeGeocoder("photon", UpstreamTimeoutError("Photon")),
        FakeGeocoder("cities", cities_found, finds_addresses=False),
    )
    assert service.search_result("MG Road") == SearchResult(cities_found, limited=True)


def test_city_only_answers_are_cached_briefly(monkeypatch: pytest.MonkeyPatch) -> None:
    ttls: list[int] = []
    monkeypatch.setattr(
        "modules.geocoding.service.cache.put", lambda _key, _value, ttl: ttls.append(ttl)
    )
    service = GeocodingService(
        FakeGeocoder("photon", UpstreamTimeoutError("Photon")),
        FakeGeocoder("cities", [AUSTIN], finds_addresses=False),
    )
    service.search_result("Austin")
    assert ttls == [EMPTY_CACHE_TTL_S]  # street search may be back in minutes


def test_geoapify_labels_streets_and_drops_repeated_segments() -> None:
    row = {"result_type": "street", "name": "MG Road Underpass", "street": "MG Road Underpass",
           "city": "Gurgaon", "county": "Gurgaon", "state": "Haryana", "country": "India",
           "country_code": "in", "lat": 28.47, "lon": 77.07}  # fmt: skip
    payload = {"results": [row, {**row, "lat": 28.48}, {**row, "housenumber": "12"}]}
    places = geoapify.parse(payload, limit=5)
    assert [p.label for p in places] == [
        "MG Road Underpass, Gurgaon, Haryana, India",
        "12 MG Road Underpass, Gurgaon, Haryana, India",
    ]


def test_geoapify_labels_us_places_the_american_way() -> None:
    row = {"name": "Navy Pier", "city": "Chicago", "state": "Illinois", "country": "United States",
           "country_code": "us", "lat": 41.89, "lon": -87.6}  # fmt: skip
    assert geoapify.parse({"results": [row]}, 5)[0].label == "Navy Pier, Chicago, IL"


def test_geoapify_sends_the_key_and_a_nearby_bias() -> None:
    client = FakeClient({"results": []})
    geocoder = geoapify.GeoapifyGeocoder(client, "test-key")  # type: ignore[arg-type]
    geocoder.search("MG Road", 5, near=LatLon(28.5355, 77.391))
    path, params = client.calls[0]
    assert path == "/v1/geocode/autocomplete"
    assert params["apiKey"] == "test-key"
    assert params["bias"] == "proximity:77.39,28.54"  # lon first; a bias, not a filter
    assert "filter" not in params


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


def test_searches_near_different_places_are_cached_apart() -> None:
    primary = FakeGeocoder("p", [DALLAS])
    service = GeocodingService(primary)
    service.search("springfield", near=LatLon(51.5, -0.1))
    service.search("springfield", near=LatLon(51.6, -0.2))  # same area: cached
    service.search("springfield", near=LatLon(37.2, -93.3))
    service.search("springfield")
    assert primary.calls == 3


def test_reverse_names_a_point_and_caches_it() -> None:
    reverse = FakeGeocoder("p", [DALLAS])
    service = GeocodingService(FakeGeocoder("s", []), reverse_geocoders=[reverse])
    point = LatLon(32.7767, -96.797)
    assert service.reverse(point) == Place("Dallas, TX", 32.7767, -96.797)
    service.reverse(point)
    assert reverse.calls == 1


def test_reverse_falls_back_to_coordinates_and_retries_later() -> None:
    reverse = FakeGeocoder("p", UpstreamTimeoutError("Photon"))
    service = GeocodingService(FakeGeocoder("s", []), reverse_geocoders=[reverse])
    point = LatLon(-33.8688, 151.2093)
    assert service.reverse(point).label == "33.8688° S, 151.2093° E"
    assert service.reverse(point).label == "33.8688° S, 151.2093° E"
    assert reverse.calls == 1  # breaker open: the second call didn't wait on it
    # Nothing was cached from the outage: once the breaker closes, the name is looked up again.
    reverse.result = [DALLAS]
    django_cache.delete(service._circuit_key(reverse))
    assert service.reverse(point).label == "Dallas, TX"


def test_reverse_without_a_provider_uses_coordinates() -> None:
    service = GeocodingService(FakeGeocoder("s", []))
    assert service.reverse(LatLon(48.8566, 2.3522)).label == "48.8566° N, 2.3522° E"


def test_reverse_tries_the_next_provider_when_one_is_down() -> None:
    down = FakeGeocoder("photon", UpstreamTimeoutError("Photon"))
    backup = FakeGeocoder("nominatim", [AUSTIN])
    service = GeocodingService(FakeGeocoder("s", []), reverse_geocoders=[down, backup])
    point = LatLon(30.2672, -97.7431)
    assert service.reverse(point).label == "Austin, TX"
    service.reverse(LatLon(30.3, -97.7))
    assert (down.calls, backup.calls) == (1, 2)  # the dead one is skipped while its breaker is open


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        (
            {"road": "West Madison Street", "suburb": "Loop", "city": "Chicago",
             "state": "Illinois", "country": "United States", "country_code": "us"},
            "West Madison Street, Chicago, IL",
        ),
        (
            {"village": "Kamianiec", "state": "Brest Region", "country": "Belarus",
             "country_code": "by"},
            "Kamianiec, Brest Region, Belarus",
        ),
    ],
)  # fmt: skip
def test_nominatim_labels(address: dict[str, str], expected: str) -> None:
    assert nominatim.label({"address": address}) == expected


def test_nominatim_has_no_name_for_the_open_sea() -> None:
    client = FakeClient({"error": "Unable to geocode"})
    geocoder = nominatim.NominatimReverseGeocoder(client, min_interval_s=0)  # type: ignore[arg-type]
    assert geocoder.reverse(LatLon(0, -30)) is None


def test_nominatim_spaces_requests_a_second_apart(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = {"now": 100.0}
    slept: list[float] = []
    monkeypatch.setattr(nominatim.time, "monotonic", lambda: clock["now"])

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        clock["now"] += seconds

    monkeypatch.setattr(nominatim.time, "sleep", sleep)
    client = FakeClient({"address": {"city": "Austin", "state": "Texas", "country_code": "us"}})
    geocoder = nominatim.NominatimReverseGeocoder(client)  # type: ignore[arg-type]
    geocoder.reverse(LatLon(30.27, -97.74))
    clock["now"] += 0.25
    place = geocoder.reverse(LatLon(30.27, -97.74))
    assert slept == [pytest.approx(0.75)]
    assert place is not None
    assert place.label == "Austin, TX"
    assert client.calls[0][1]["format"] == "jsonv2"


@pytest.mark.parametrize(
    ("key", "order"),
    [
        ("test-key", ["Geoapify", "Photon", "Open-Meteo geocoding"]),
        ("", ["Photon", "Open-Meteo geocoding"]),
    ],
)
def test_search_order_puts_geoapify_first_when_keyed(
    settings: Settings, key: str, order: list[str]
) -> None:
    # With a key, Geoapify answers first, so a Photon outage costs a search nothing (D-19).
    from config import services

    settings.PROVIDERS = {**settings.PROVIDERS, "GEOAPIFY_API_KEY": key}
    services.geocoding_service.cache_clear()
    try:
        names = [g.name for g in services.geocoding_service().geocoders]
    finally:
        services.geocoding_service.cache_clear()
    assert names == order
