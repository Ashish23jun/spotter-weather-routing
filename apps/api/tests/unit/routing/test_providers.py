"""Valhalla and OSRM adapters against synthetic responses (no network)."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from core.http import UpstreamUnavailableError
from modules.routing.providers import osrm, valhalla
from modules.routing.providers.osrm import OsrmProvider
from modules.routing.providers.valhalla import ValhallaProvider
from modules.routing.types import DistanceLimitError, NoRouteError
from modules.shared.geo import LatLon
from tests.helpers import client_for, encode_polyline

A, B, C = LatLon(40.0, -100.0), LatLon(40.0, -99.0), LatLon(41.0, -99.0)


def _leg(points: list[LatLon], maneuvers: list[dict[str, Any]]) -> dict[str, Any]:
    return {"shape": encode_polyline(points), "maneuvers": maneuvers}


# --- Valhalla ------------------------------------------------------------------------------


def test_valhalla_time_is_spread_by_segment_length() -> None:
    pts = [LatLon(40.0, -100.0), LatLon(40.0, -99.9), LatLon(40.0, -99.6)]  # 1 : 3 lengths
    trip = {"legs": [_leg(pts, [{"begin_shape_index": 0, "end_shape_index": 2, "time": 400}])]}
    route = valhalla.parse_trip(trip)
    assert route.segment_seconds == pytest.approx((100, 300), rel=1e-3)
    assert route.drive_seconds == pytest.approx(400)


def test_valhalla_legs_share_their_joining_point_once() -> None:
    leg1 = _leg([A, B], [{"begin_shape_index": 0, "end_shape_index": 1, "time": 60}])
    leg2 = _leg([B, C], [{"begin_shape_index": 0, "end_shape_index": 1, "time": 90}])
    route = valhalla.parse_trip({"legs": [leg1, leg2]})
    assert len(route.points) == 3
    assert route.segment_seconds == pytest.approx((60, 90))


def test_valhalla_main_roads_rank_by_length_and_drop_direction() -> None:
    maneuvers = [
        {"street_names": ["I 80 West"], "length": 300},
        {"street_names": ["US 30"], "length": 50},
        {"street_names": ["I 80 East", "I 76"], "length": 100},
    ]
    assert valhalla.main_roads(maneuvers) == "I 80 / I 76"
    assert valhalla.main_roads([]) == ""


def _valhalla(handler: Any) -> ValhallaProvider:
    return ValhallaProvider(client_for(handler, "Valhalla"))


def test_valhalla_request_sends_weight_in_tonnes_and_via_as_through() -> None:
    seen: dict[str, Any] = {}
    trip = {"legs": [_leg([A, B], [{"begin_shape_index": 0, "end_shape_index": 1, "time": 60}])]}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"trip": trip})

    _valhalla(handler).routes(A, B, gross_weight_lb=73_000, via=C, alternates=2)
    assert seen["costing"] == "truck"
    assert seen["costing_options"]["truck"]["weight"] == pytest.approx(33.11, abs=0.01)
    assert seen["locations"][1]["type"] == "through"
    assert "alternates" not in seen  # a via route never asks for alternates


def test_valhalla_returns_primary_then_alternates() -> None:
    trip = {"legs": [_leg([A, B], [{"begin_shape_index": 0, "end_shape_index": 1, "time": 60}])]}
    alt = {"legs": [_leg([A, C], [{"begin_shape_index": 0, "end_shape_index": 1, "time": 80}])]}
    body = {"trip": trip, "alternates": [{"trip": alt}]}
    routes = _valhalla(lambda _r: httpx.Response(200, json=body)).routes(
        A, B, gross_weight_lb=50_000, alternates=2
    )
    assert [r.drive_seconds for r in routes] == pytest.approx([60, 80])


@pytest.mark.parametrize(
    ("code", "error"),
    [(154, DistanceLimitError), (171, NoRouteError), (442, NoRouteError)],
)
def test_valhalla_error_codes(code: int, error: type[Exception]) -> None:
    provider = _valhalla(lambda _r: httpx.Response(400, json={"error_code": code, "error": "x"}))
    with pytest.raises(error):
        provider.routes(A, B, gross_weight_lb=50_000)


def test_valhalla_retries_a_no_path_answer_with_wider_snapping() -> None:
    trip = {"legs": [_leg([A, B], [{"begin_shape_index": 0, "end_shape_index": 1, "time": 60}])]}
    sent: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        sent.append(body)
        if "radius" not in body["locations"][0]:  # a truck-restricted city-centre street
            return httpx.Response(400, json={"error_code": 442, "error": "No path"})
        return httpx.Response(200, json={"trip": trip})

    routes = _valhalla(handler).routes(A, B, gross_weight_lb=50_000)
    assert len(routes) == 1
    assert [loc.get("radius") for loc in sent[1]["locations"]] == [
        valhalla.SNAP_RADIUS_M,
        valhalla.SNAP_RADIUS_M,
    ]


def test_valhalla_first_try_snaps_exactly() -> None:
    trip = {"legs": [_leg([A, B], [{"begin_shape_index": 0, "end_shape_index": 1, "time": 60}])]}
    sent: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"trip": trip})

    _valhalla(handler).routes(A, B, gross_weight_lb=50_000)
    assert len(sent) == 1
    assert all("radius" not in loc for loc in sent[0]["locations"])


def test_valhalla_unknown_rejection_is_unavailable() -> None:
    provider = _valhalla(lambda _r: httpx.Response(400, json={"error_code": 999}))
    with pytest.raises(UpstreamUnavailableError):
        provider.routes(A, B, gross_weight_lb=50_000)


# --- OSRM ----------------------------------------------------------------------------------


def _osrm_route(
    points: list[LatLon], durations: list[float] | None, total: float
) -> dict[str, Any]:
    leg: dict[str, Any] = {"summary": "I 80, US 30"}
    if durations is not None:
        leg["annotation"] = {"duration": durations}
    return {"geometry": encode_polyline(points), "duration": total, "legs": [leg]}


def test_osrm_uses_annotations_when_aligned() -> None:
    route = osrm.parse_route(_osrm_route([A, B, C], [30.0, 70.0], 100.0))
    assert route.segment_seconds == (30.0, 70.0)
    assert route.via == "I 80 / US 30"


def test_osrm_falls_back_to_distance_share_when_annotations_misaligned() -> None:
    pts = [LatLon(40.0, -100.0), LatLon(40.0, -99.9), LatLon(40.0, -99.6)]
    route = osrm.parse_route(_osrm_route(pts, [5.0], 400.0))  # one value for two segments
    assert route.segment_seconds == pytest.approx((100, 300), rel=1e-3)


def test_osrm_main_roads_dedupe_across_legs() -> None:
    route = {"legs": [{"summary": "I 80, I 76"}, {"summary": "I 76, US 6"}]}
    assert osrm.main_roads(route) == "I 80 / I 76"


def test_osrm_no_route() -> None:
    provider = OsrmProvider(
        client_for(lambda _r: httpx.Response(400, json={"code": "NoRoute", "message": "x"}))
    )
    with pytest.raises(NoRouteError):
        provider.routes(A, B, gross_weight_lb=0)


@pytest.mark.parametrize(("moved_m", "ok"), [(40.0, True), (4_900.0, True), (5_534_803.0, False)])
def test_osrm_refuses_a_point_moved_far_to_reach_a_road(moved_m: float, ok: bool) -> None:
    # From London, OSRM answers "Ok" for New York by moving it to the coast of Portugal.
    body = {
        "code": "Ok",
        "routes": [_osrm_route([A, B], [60], 60)],
        "waypoints": [{"distance": 14.0}, {"distance": moved_m}],
    }
    provider = OsrmProvider(client_for(lambda _r: httpx.Response(200, json=body)))
    if ok:
        assert len(provider.routes(A, B, gross_weight_lb=0)) == 1
    else:
        with pytest.raises(NoRouteError, match="5,535 km"):
            provider.routes(A, B, gross_weight_lb=0)


def test_osrm_request_shape() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"code": "Ok", "routes": [_osrm_route([A, B], [60], 60)]})

    OsrmProvider(client_for(handler)).routes(A, B, gross_weight_lb=0, via=C)
    url = seen[0].url
    assert (
        url.path
        == "/route/v1/driving/-100.000000,40.000000;-99.000000,41.000000;-99.000000,40.000000"
    )
    assert url.params["alternatives"] == "false"
    assert url.params["continue_straight"] == "true"


def test_osrm_main_roads_rank_steps_by_distance_and_read_local_names_by_number() -> None:
    step = lambda name, ref, km: {"name": name, "ref": ref, "distance": km * 1000}  # noqa: E731
    route = {
        "legs": [
            {
                "summary": "جاده هرات-قندهار, د کندهار - هرات لويه لار",
                "steps": [
                    step("جاده هرات-قندهار", "NH0102", 443),
                    step("د کندهار - هرات لويه لار", "NH0102", 106),
                    step("Bundelkhand Expressway बुंदेलखंड एक्सप्रेसवे", "NH30;AH1", 200),
                    step("بلوار", None, 300),  # no number: left out
                    step("", None, 900),
                ],
            }
        ]
    }
    assert osrm.main_roads(route) == "NH0102 / Bundelkhand Expressway"


def test_valhalla_main_roads_skip_names_in_other_scripts() -> None:
    maneuvers = [
        {"street_names": ["جاده هرات-قندهار", "NH0102"], "length": 400},
        {"street_names": ["Yamuna Expressway यमुना एक्सप्रेसवे"], "length": 100},
    ]
    assert valhalla.main_roads(maneuvers) == "NH0102 / Yamuna Expressway"
