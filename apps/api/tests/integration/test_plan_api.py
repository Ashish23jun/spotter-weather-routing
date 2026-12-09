"""/plan, /heatmap and /geocode end to end, with fake providers behind the real services.

Every error code in design doc §10.4 that the API itself can produce is exercised here.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from typing import Any

import pytest
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from config import services
from core.http import UpstreamRateLimitedError
from modules.geocoding.service import GeocodingService
from modules.geocoding.types import Place
from modules.routing.service import RoutingService
from modules.routing.types import NoRouteError, RawRoute
from modules.shared.geo import LatLon, destination
from modules.trips.serializers import HeatmapResponseSerializer, PlanResponseSerializer
from modules.trips.service import TripService, TruckConfig
from modules.weather.sampling import HourlySeries
from modules.weather.service import WeatherService
from tests.helpers import calm_series, line, raw_route

ORIGIN = LatLon(40.0, -100.0)
DEST = destination(ORIGIN, 90, 300)
WINDY_NORTH_OF = 40.3  # the fake forecast blows hard north of this latitude


def _via(bearing: float, offset_mi: float) -> RawRoute:
    corner = destination(destination(ORIGIN, 90, 150), bearing, offset_mi)
    return raw_route([ORIGIN, corner, DEST], via=f"Road {bearing:.0f}")


STRAIGHT = raw_route(line(ORIGIN, 90, 300, 30), via="I 1")
NORTH = _via(0, 40)  # crosses the windy band
SOUTH = _via(180, 40)


@dataclass
class FakeGeocoder:
    name: str = "fake"
    finds_addresses: bool = True
    places: dict[str, Place] = field(
        default_factory=lambda: {
            "origin town": Place("Origin Town, KS", ORIGIN.lat, ORIGIN.lon),
            "dest city": Place("Dest City, KS", DEST.lat, DEST.lon),
        }
    )

    def search(self, query: str, limit: int, near: LatLon | None = None) -> list[Place]:
        place = self.places.get(query.lower())
        return [place] if place else []

    def reverse(self, point: LatLon) -> Place | None:
        return Place("Near Origin Town, KS", point.lat, point.lon) if point == ORIGIN else None


@dataclass
class FakeRouter:
    routes_out: list[RawRoute] | Exception
    name: str = "fake-truck"
    truck_aware: bool = True

    def routes(self, origin: LatLon, destination: LatLon, *, gross_weight_lb: float,
               via: LatLon | None = None, alternates: int = 0) -> list[RawRoute]:  # fmt: skip
        if isinstance(self.routes_out, Exception):
            raise self.routes_out
        if via is not None:
            raise NoRouteError("fake routers have no via routes")
        return self.routes_out


@dataclass
class FakeForecast:
    wind_mph: float = 50.0  # north of WINDY_NORTH_OF
    error: Exception | None = None
    name: str = "fake"

    def fetch(self, points: Sequence[LatLon], start_unix: int, end_unix: int) -> list[HourlySeries]:
        if self.error:
            raise self.error
        hours = (end_unix - start_unix) // 3600 + 1
        return [
            calm_series(start_unix, hours, wind=self.wind_mph if p.lat > WINDY_NORTH_OF else 5.0)
            for p in points
        ]


@dataclass
class World:
    routes: list[RawRoute] | Exception = field(default_factory=lambda: [STRAIGHT, NORTH, SOUTH])
    forecast: FakeForecast = field(default_factory=FakeForecast)
    clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    max_trip_mi: float = 3_500
    weather_max_points: int = 350


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> World:
    w = World()

    def build() -> TripService:
        router = FakeRouter(w.routes)
        return TripService(
            GeocodingService(FakeGeocoder()),
            RoutingService(router, FakeRouter(w.routes, name="fake-car", truck_aware=False)),
            WeatherService(w.forecast, clock=w.clock),
            TruckConfig(tare_lb=35_000, max_mph=65, max_trip_mi=w.max_trip_mi,
                        heatmap_max_nodes=200, weather_max_points=w.weather_max_points),
        )  # fmt: skip

    monkeypatch.setattr(services, "trip_service", build)
    monkeypatch.setattr(
        services,
        "geocoding_service",
        lambda: GeocodingService(FakeGeocoder(), reverse_geocoders=[FakeGeocoder()]),
    )
    return w


def _departure(hours: float = 1) -> str:
    when = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) + timedelta(hours=hours)
    return when.isoformat().replace("+00:00", "Z")


def _plan_body(**overrides: Any) -> dict[str, Any]:
    return {
        "origin": {"text": "Origin Town"},
        "destination": {"text": "Dest City"},
        "departure": _departure(),
        "load_lb": 20_000,
        "interval_mi": 25,
    } | overrides


def _plan(client: APIClient, **overrides: Any) -> Any:
    return client.post("/api/v1/plan/", _plan_body(**overrides), format="json")


def _unix(iso: str) -> float:
    return datetime.fromisoformat(iso).timestamp()


def _error(response: Any) -> dict[str, Any]:
    return dict(response.json()["error"])


# --- happy path ----------------------------------------------------------------------------


def test_plan_matches_the_documented_schema(api_client: APIClient, world: World) -> None:
    response = _plan(api_client)
    assert response.status_code == 200, response.json()
    body = response.json()
    schema = PlanResponseSerializer(data=body)
    assert schema.is_valid(), schema.errors
    assert [r["id"] for r in body["routes"]] == ["A", "B", "C"]
    assert body["origin"]["label"] == "Origin Town, KS"
    assert body["truck_aware"] is True
    assert body["warnings"] == []


def test_windy_route_is_ranked_last_and_explained(api_client: APIClient, world: World) -> None:
    body = _plan(api_client, load_lb=20_000).json()
    routes = {r["id"]: r for r in body["routes"]}
    # 50 mph is Severe for a 20,000 lb load; the northern route crosses it.
    assert routes["B"]["metrics"]["max_level"] == 3
    assert routes["B"]["metrics"]["miles_by_level"]["severe"] > 0
    assert body["recommendation"]["route_id"] != "B"
    assert body["recommendation"]["ranking"][-1] == "B"
    assert routes["B"]["recommended"] is False
    assert sum(r["recommended"] for r in body["routes"]) == 1


def test_heavy_load_turns_the_same_wind_into_no_travel(api_client: APIClient, world: World) -> None:
    body = _plan(api_client, load_lb=35_000).json()  # > 30,000 lb in 45–54 mph wind
    north = next(r for r in body["routes"] if r["via"] == "Road 0")
    worst = max(north["checkpoints"], key=lambda c: c["level"])
    assert worst["level"] == 4
    assert {"condition": "wind", "value": 50.0, "level": 4,
            "rule": "LOAD_WIND_45_54_OVER_30000_LB"} in worst["factors"]  # fmt: skip


def test_checkpoints_cover_the_route_exactly(api_client: APIClient, world: World) -> None:
    route = _plan(api_client, interval_mi=10).json()["routes"][0]
    cps = route["checkpoints"]
    assert cps[0]["mile"] == 0
    assert cps[-1]["mile"] == pytest.approx(route["distance_mi"], abs=0.1)
    assert cps[0]["coverage_mi"][0] == 0
    for a, b in pairwise(cps):
        assert a["coverage_mi"][1] == b["coverage_mi"][0]
    assert cps[1]["mile"] == 10


def test_hos_adds_rest_to_long_trips_only_when_asked(api_client: APIClient, world: World) -> None:
    far = destination(ORIGIN, 90, 900)
    world.routes = [raw_route(line(ORIGIN, 90, 900, 90))]
    picked = {"text": "", "lat": far.lat, "lon": far.lon}
    with_hos = _plan(api_client, destination=picked, interval_mi=50).json()["routes"][0]
    assert {s["type"] for s in with_hos["stops"]} == {"break", "rest"}
    assert with_hos["total_seconds"] > with_hos["drive_seconds"]
    no_hos = _plan(api_client, destination=picked, interval_mi=50, apply_hos=False).json()
    route = no_hos["routes"][0]
    assert route["stops"] == []
    assert route["total_seconds"] == route["drive_seconds"]


def test_overweight_and_fewer_routes_are_warnings(api_client: APIClient, world: World) -> None:
    world.routes = [STRAIGHT]
    body = _plan(api_client, load_lb=50_000).json()
    assert [w["code"] for w in body["warnings"]] == ["OVERWEIGHT", "FEWER_ROUTES"]
    overweight = body["warnings"][0]
    assert "80,000 lb US federal limit" in overweight["message"]
    assert (overweight["gross_lb"], overweight["limit_lb"]) == (85_000, 80_000)
    assert body["warnings"][1]["gross_lb"] is None
    assert body["recommendation"]["criterion"] == "only_route"
    assert body["driving_rules"] == "US"


# --- worldwide (design doc D-11) -----------------------------------------------------------

BERLIN = {"text": "Berlin, Germany", "lat": 52.52, "lon": 13.405}


def test_a_european_trip_uses_eu_rest_rules(api_client: APIClient, world: World) -> None:
    far = destination(ORIGIN, 90, 900)
    world.routes = [raw_route(line(ORIGIN, 90, 900, 90))]
    picked = {"text": "", "lat": far.lat, "lon": far.lon}
    body = _plan(api_client, origin=BERLIN, destination=picked, interval_mi=50).json()
    assert body["driving_rules"] == "EU"
    assert body["origin"]["label"] == "Berlin, Germany"
    first, second = body["routes"][0]["stops"][:2]
    # 45 min break after 4.5 h of driving, then 11 h rest after 9 h (EC 561/2006).
    assert first["type"] == "break"
    assert _unix(first["end"]) - _unix(first["start"]) == 45 * 60
    assert _unix(first["start"]) - _unix(body["departure"]) == 4.5 * 3600
    assert second["type"] == "rest"
    assert _unix(second["end"]) - _unix(second["start"]) == 11 * 3600


def test_eu_weight_limit_is_40_tonnes(api_client: APIClient, world: World) -> None:
    body = _plan(api_client, origin=BERLIN, load_lb=50_000).json()  # 85,000 lb gross
    assert "OVERWEIGHT" not in [w["code"] for w in body["warnings"]]
    body = _plan(api_client, origin=BERLIN, load_lb=60_000).json()  # 95,000 lb gross
    assert "40 t" in body["warnings"][0]["message"]
    assert round(body["warnings"][0]["limit_lb"]) == 88_185


PUNE = {"text": "Pune, India", "lat": 18.52, "lon": 73.86}


def test_no_us_weight_limit_outside_modeled_regions(api_client: APIClient, world: World) -> None:
    # 85,000 lb gross is over the US limit, but India's limit isn't modeled: no OVERWEIGHT.
    body = _plan(api_client, origin=PUNE, load_lb=50_000).json()
    codes = [w["code"] for w in body["warnings"]]
    assert "OVERWEIGHT" not in codes
    heavy = body["warnings"][codes.index("WEIGHT_LIMIT_UNKNOWN")]
    assert (heavy["gross_lb"], heavy["limit_lb"]) == (85_000, None)
    assert "US" not in heavy["message"]
    light = _plan(api_client, origin=PUNE, load_lb=40_000).json()  # 75,000 lb gross
    assert "WEIGHT_LIMIT_UNKNOWN" not in [w["code"] for w in light["warnings"]]


def test_elsewhere_the_us_rules_are_applied_and_said(api_client: APIClient, world: World) -> None:
    pune = {"text": "Pune, Maharashtra, India", "lat": 18.52, "lon": 73.86}
    body = _plan(api_client, origin=pune).json()
    assert body["driving_rules"] == "US"
    assert "RULES_ASSUMED" in [w["code"] for w in body["warnings"]]
    no_hos = _plan(api_client, origin=pune, apply_hos=False).json()
    assert "RULES_ASSUMED" not in [w["code"] for w in no_hos["warnings"]]


# --- errors --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"interval_mi": 15}, "interval_mi"),
        ({"load_lb": 80_001}, "load_lb"),
        ({"load_lb": -1}, "load_lb"),
        ({"departure": "2020-01-01T00:00:00Z"}, "departure"),
        ({"departure": _departure(24 * 8)}, "departure"),
        ({"origin": {"text": "x", "lat": 40.0}}, "origin"),
        ({"destination": {"text": ""}}, "destination"),
    ],
)
def test_validation_errors_name_the_field(
    api_client: APIClient, world: World, overrides: dict[str, Any], field: str
) -> None:
    response = _plan(api_client, **overrides)
    assert response.status_code == 400
    error = _error(response)
    assert error["code"] == "VALIDATION_ERROR"
    assert error["field"] == field


@pytest.mark.parametrize(
    ("overrides", "code", "field"),
    [
        ({"destination": {"text": "Springfeld"}}, "LOCATION_NOT_FOUND", "destination"),
        ({"destination": {"text": "Origin Town"}}, "SAME_LOCATION", "destination"),
    ],
)
def test_place_errors(
    api_client: APIClient, world: World, overrides: dict[str, Any], code: str, field: str
) -> None:
    response = _plan(api_client, **overrides)
    assert response.status_code == 422
    assert _error(response) == {
        "code": code,
        "field": field,
        "message": _error(response)["message"],
    }


def test_no_route(api_client: APIClient, world: World) -> None:
    world.routes = NoRouteError("island")
    response = _plan(api_client)
    assert (response.status_code, _error(response)["code"]) == (422, "NO_ROUTE")


def test_trip_too_long(api_client: APIClient, world: World) -> None:
    world.max_trip_mi = 100
    response = _plan(api_client)
    assert (response.status_code, _error(response)["code"]) == (422, "TRIP_TOO_LONG")


def test_interval_too_fine_suggests_a_wider_spacing(api_client: APIClient, world: World) -> None:
    world.weather_max_points = 20
    response = _plan(api_client, interval_mi=10)
    error = _error(response)
    assert (response.status_code, error["code"], error["field"]) == (
        422,
        "INTERVAL_TOO_FINE",
        "interval_mi",
    )
    assert "25-mile" in error["message"]


def test_outside_forecast_horizon(api_client: APIClient, world: World) -> None:
    world.clock = lambda: datetime.now(UTC) - timedelta(days=16)  # forecast ended an hour ago
    response = _plan(api_client, departure=_departure(6))
    assert (response.status_code, _error(response)["code"]) == (422, "OUTSIDE_FORECAST_HORIZON")


def test_rate_limited_weather_is_503_with_retry_after(api_client: APIClient, world: World) -> None:
    world.forecast.error = UpstreamRateLimitedError("Open-Meteo", 42)
    response = _plan(api_client)
    assert response.status_code == 503
    assert response["Retry-After"] == "42"
    assert _error(response)["code"] == "UPSTREAM_RATE_LIMITED"


def test_our_own_rate_limit(
    api_client: APIClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"geocode": "2/min"})
    codes = [api_client.get("/api/v1/geocode/", {"q": "dest city"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


# --- heatmap -------------------------------------------------------------------------------


def test_heatmap_returns_49_hourly_values_per_node(api_client: APIClient, world: World) -> None:
    grid = _plan(api_client).json()["heatmap_grid"]
    response = api_client.post(
        "/api/v1/heatmap/",
        {
            "step_deg": grid["step_deg"],
            "nodes": grid["nodes"],
            "departure": _departure(),
            "load_lb": 20_000,
        },
        format="json",
    )
    assert response.status_code == 200, response.json()
    body = response.json()
    assert HeatmapResponseSerializer(data=body).is_valid()
    assert body["hours"] == 49
    assert len(body["values"]) == len(grid["nodes"])
    assert all(len(row) == 49 for row in body["values"])
    windy = [row[0] for node, row in zip(body["nodes"], body["values"], strict=True)
             if node[1] > WINDY_NORTH_OF + 0.1]  # fmt: skip
    assert windy
    assert all(3 <= v < 4 for v in windy)  # Severe band of the 0–4 index


@pytest.mark.parametrize(
    "overrides",
    [{"step_deg": 0.3}, {"nodes": []}, {"nodes": [[-100.0, 40.0, 1.0]]}, {"nodes": [[10.0, 86.0]]}],
)
def test_heatmap_rejects_bad_grids(
    api_client: APIClient, world: World, overrides: dict[str, Any]
) -> None:
    body = {"step_deg": 0.5, "nodes": [[-100.0, 40.0]], "departure": _departure(), "load_lb": 0}
    response = api_client.post("/api/v1/heatmap/", body | overrides, format="json")
    assert response.status_code == 400
    assert _error(response)["code"] == "VALIDATION_ERROR"


# --- geocode -------------------------------------------------------------------------------


def test_geocode(api_client: APIClient, world: World) -> None:
    response = api_client.get("/api/v1/geocode/", {"q": "Dest City"})
    assert response.status_code == 200
    assert response.json() == {
        "results": [{"label": "Dest City, KS", "lat": DEST.lat, "lon": DEST.lon}],
        "limited": False,
    }


def test_geocode_accepts_a_nearby_bias(api_client: APIClient, world: World) -> None:
    response = api_client.get("/api/v1/geocode/", {"q": "Dest City", "lat": 40, "lon": -100})
    assert response.status_code == 200
    assert response.json()["results"][0]["label"] == "Dest City, KS"
    half = api_client.get("/api/v1/geocode/", {"q": "Dest City", "lat": 40})
    assert half.status_code == 400


def test_reverse_geocode_names_a_point(api_client: APIClient, world: World) -> None:
    response = api_client.get("/api/v1/reverse-geocode/", {"lat": ORIGIN.lat, "lon": ORIGIN.lon})
    assert response.json() == {"label": "Near Origin Town, KS", "lat": 40.0, "lon": -100.0}


def test_reverse_geocode_falls_back_to_coordinates(api_client: APIClient, world: World) -> None:
    response = api_client.get("/api/v1/reverse-geocode/", {"lat": -33.8688, "lon": 151.2093})
    assert response.json()["label"] == "33.8688° S, 151.2093° E"


def test_reverse_geocode_validates_the_point(api_client: APIClient, world: World) -> None:
    response = api_client.get("/api/v1/reverse-geocode/", {"lat": 95, "lon": 0})
    assert (response.status_code, _error(response)["field"]) == (400, "lat")


def test_geocode_needs_a_query(api_client: APIClient, world: World) -> None:
    response = api_client.get("/api/v1/geocode/", {"q": "x"})
    assert (response.status_code, _error(response)["field"]) == (400, "q")
