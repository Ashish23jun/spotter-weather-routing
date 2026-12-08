"""Provider choice, fallback and alternate top-up (design doc §6.6, §7.2)."""

from __future__ import annotations

from dataclasses import dataclass, field

import pytest

from core.exceptions import ApiError
from core.http import UpstreamTimeoutError
from modules.routing.service import RoutingService
from modules.routing.types import DistanceLimitError, NoRouteError, RawRoute
from modules.shared.geo import LatLon, destination
from tests.helpers import line, raw_route

ORIGIN = LatLon(40.0, -100.0)
DEST = destination(ORIGIN, 90, 300)
EAST = raw_route(line(ORIGIN, 90, 300, 60))


def _bent(bearing: float) -> RawRoute:
    """Origin → a point off to one side → destination: distinct from EAST, not much slower."""
    corner = destination(destination(ORIGIN, 90, 150), bearing, 40)
    return raw_route([*line(ORIGIN, 90, 0, 1)[:1], corner, DEST])


NORTH, SOUTH = _bent(0), _bent(180)


@dataclass
class FakeRouter:
    name: str
    truck_aware: bool
    result: list[RawRoute] | Exception = field(default_factory=list)
    via_result: RawRoute | Exception | None = None
    calls: list[LatLon | None] = field(default_factory=list)

    def routes(
        self,
        origin: LatLon,
        destination: LatLon,
        *,
        gross_weight_lb: float,
        via: LatLon | None = None,
        alternates: int = 0,
    ) -> list[RawRoute]:
        self.calls.append(via)
        outcome = self.result if via is None else self.via_result
        if isinstance(outcome, Exception):
            raise outcome
        if outcome is None:
            raise NoRouteError("none")
        return outcome if isinstance(outcome, list) else [outcome]


def _service(truck: FakeRouter, car: FakeRouter | None = None) -> RoutingService:
    return RoutingService(truck, car or FakeRouter("car", False, [EAST, NORTH, SOUTH]))


def test_uses_truck_router_and_its_alternates() -> None:
    truck = FakeRouter("truck", True, [EAST, NORTH, SOUTH])
    result = _service(truck).get_routes(ORIGIN, DEST, gross_weight_lb=70_000)
    assert result.provider == "truck"
    assert result.truck_aware
    assert result.routes == [EAST, NORTH, SOUTH]
    assert result.warnings == []


def test_long_trips_skip_the_truck_router() -> None:
    truck = FakeRouter("truck", True, [EAST])
    far = destination(ORIGIN, 90, 1_000)
    car = FakeRouter("car", False, [raw_route(line(ORIGIN, 90, 1_000, 100))])
    result = RoutingService(truck, car).get_routes(ORIGIN, far, gross_weight_lb=70_000)
    assert truck.calls == []
    assert result.provider == "car"
    assert not result.truck_aware
    assert "NO_TRUCK_PROFILE" in [w.code for w in result.warnings]


@pytest.mark.parametrize("error", [DistanceLimitError("x"), UpstreamTimeoutError("Valhalla")])
def test_falls_back_to_car_router(error: Exception) -> None:
    truck = FakeRouter("truck", True, error)
    result = _service(truck).get_routes(ORIGIN, DEST, gross_weight_lb=70_000)
    assert result.provider == "car"
    assert [w.code for w in result.warnings] == ["PROVIDER_FALLBACK"]


def test_no_truck_route_falls_back_to_the_road_network_and_says_so() -> None:
    truck = FakeRouter("truck", True, NoRouteError("restricted centre"))
    car = FakeRouter("car", False, [EAST])
    result = RoutingService(truck, car).get_routes(ORIGIN, DEST, gross_weight_lb=70_000)
    assert result.provider == "car"
    assert not result.truck_aware
    assert "NO_TRUCK_ROUTE" in [n.code for n in result.warnings]


def test_no_road_at_all_is_a_domain_error() -> None:
    truck = FakeRouter("truck", True, NoRouteError("island"))
    car = FakeRouter("car", False, NoRouteError("island"))
    with pytest.raises(ApiError) as info:
        RoutingService(truck, car).get_routes(ORIGIN, DEST, gross_weight_lb=70_000)
    assert info.value.code == "NO_ROUTE"


def test_tops_up_with_via_routes() -> None:
    truck = FakeRouter("truck", True, [EAST], via_result=NORTH)
    result = _service(truck).get_routes(ORIGIN, DEST, gross_weight_lb=70_000)
    # Four via candidates are tried; identical results count once.
    assert len(truck.calls) == 1 + 4
    assert result.routes == [EAST, NORTH]
    assert [w.code for w in result.warnings] == ["FEWER_ROUTES"]


def test_failed_via_routes_leave_fewer_routes() -> None:
    truck = FakeRouter("truck", True, [EAST], via_result=UpstreamTimeoutError("Valhalla"))
    result = _service(truck).get_routes(ORIGIN, DEST, gross_weight_lb=70_000)
    assert result.routes == [EAST]
    assert result.warnings[0].message == "Only one distinct route exists for this trip."


def test_results_are_cached_by_weight_bucket() -> None:
    truck = FakeRouter("truck", True, [EAST, NORTH, SOUTH])
    service = _service(truck)
    service.get_routes(ORIGIN, DEST, gross_weight_lb=70_000)
    service.get_routes(ORIGIN, DEST, gross_weight_lb=70_400)  # same 1,000 lb bucket
    assert len(truck.calls) == 1
    service.get_routes(ORIGIN, DEST, gross_weight_lb=72_000)
    assert len(truck.calls) == 2
