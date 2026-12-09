"""Valhalla ``truck`` costing (weight-aware). Public FOSSGIS server, keyless, fair use."""

from __future__ import annotations

import re
from typing import Any

from core.http import HttpClient, UpstreamRejectedError, UpstreamUnavailableError
from modules.routing.names import latin_name, top_roads
from modules.routing.types import DistanceLimitError, NoRouteError, RawRoute
from modules.shared.geo import LatLon, decode_polyline, haversine_mi

LB_PER_METRIC_TON = 2204.62
TOP_SPEED_KMH = 105  # ≈ 65 mph (design doc §6.1)
_NO_ROUTE_CODES = frozenset({170, 171, 172, 442, 443})
_DISTANCE_LIMIT_CODES = frozenset({154})
# A point in a city centre often snaps to a street trucks may not use (pedestrian zones, access
# restrictions), and Valhalla then finds no truck path at all. After a no-path answer we try
# once more letting each end snap to any road within this radius, like a depot near the centre.
SNAP_RADIUS_M = 1000
_DIRECTION_SUFFIX = re.compile(r"\s+(North|South|East|West|N|S|E|W)$", re.IGNORECASE)


def _segment_seconds(
    points: list[LatLon], maneuvers: list[dict[str, Any]], offset: int
) -> list[float]:
    """Spread each maneuver's time over its shape segments in proportion to their length."""
    seconds = [0.0] * (len(points) - 1)
    for m in maneuvers:
        begin, end = offset + m["begin_shape_index"], offset + m["end_shape_index"]
        if end <= begin:
            continue
        lengths = [haversine_mi(points[i], points[i + 1]) for i in range(begin, end)]
        total = sum(lengths)
        for k, i in enumerate(range(begin, end)):
            share = lengths[k] / total if total > 0 else 1 / (end - begin)
            seconds[i] += m["time"] * share
    return seconds


def main_roads(maneuvers: list[dict[str, Any]], top: int = 2) -> str:
    """The longest roads by length. Valhalla lists a road's names and numbers together, so a
    road named only in another script still shows by its number (`modules.routing.names`)."""
    return top_roads(
        (latin_name(_DIRECTION_SUFFIX.sub("", name)), float(m.get("length", 0)))
        for m in maneuvers
        for name in m.get("street_names") or []
    )


def parse_trip(trip: dict[str, Any]) -> RawRoute:
    """Concatenate legs. Consecutive legs share their joining point, so it is kept once; each
    leg's segment times then line up exactly with the points it adds."""
    points: list[LatLon] = []
    seconds: list[float] = []
    maneuvers: list[dict[str, Any]] = []
    for leg in trip["legs"]:
        leg_points = decode_polyline(leg["shape"], precision=6)
        leg_maneuvers = leg.get("maneuvers", [])
        seconds.extend(_segment_seconds(leg_points, leg_maneuvers, 0))
        points.extend(leg_points[1:] if points else leg_points)
        maneuvers.extend(leg_maneuvers)
    return RawRoute(tuple(points), tuple(seconds), main_roads(maneuvers), "valhalla")


def _location(point: LatLon, *, through: bool = False, radius_m: int = 0) -> dict[str, Any]:
    loc: dict[str, Any] = {"lat": round(point.lat, 6), "lon": round(point.lon, 6)}
    if radius_m:
        loc["radius"] = radius_m
    if through:
        loc |= {"type": "through", "search_filter": {"min_road_class": "primary"}}
    return loc


class ValhallaProvider:
    name = "valhalla"
    truck_aware = True

    def __init__(self, client: HttpClient) -> None:
        self._client = client

    def routes(
        self,
        origin: LatLon,
        destination: LatLon,
        *,
        gross_weight_lb: float,
        via: LatLon | None = None,
        alternates: int = 0,
    ) -> list[RawRoute]:
        try:
            return self._routes(origin, destination, gross_weight_lb, via, alternates, 0)
        except NoRouteError:
            return self._routes(
                origin, destination, gross_weight_lb, via, alternates, SNAP_RADIUS_M
            )

    def _routes(
        self,
        origin: LatLon,
        destination: LatLon,
        gross_weight_lb: float,
        via: LatLon | None,
        alternates: int,
        radius_m: int,
    ) -> list[RawRoute]:
        locations = [_location(origin, radius_m=radius_m)]
        if via is not None:
            locations.append(_location(via, through=True))
        locations.append(_location(destination, radius_m=radius_m))
        payload: dict[str, Any] = {
            "locations": locations,
            "costing": "truck",
            "costing_options": {
                "truck": {
                    "weight": round(gross_weight_lb / LB_PER_METRIC_TON, 2),
                    "top_speed": TOP_SPEED_KMH,
                }
            },
            "units": "miles",
            "directions_type": "maneuvers",
        }
        if via is None and alternates:
            payload["alternates"] = alternates
        try:
            data = self._client.post_json("/route", payload)
        except UpstreamRejectedError as exc:
            body = exc.body if isinstance(exc.body, dict) else {}
            code = body.get("error_code")
            if code in _DISTANCE_LIMIT_CODES:
                raise DistanceLimitError(body.get("error", "distance limit")) from exc
            if code in _NO_ROUTE_CODES:
                raise NoRouteError(body.get("error", "no route")) from exc
            raise UpstreamUnavailableError("Valhalla routing", f"error {code}") from exc
        trips = [data["trip"], *(alt["trip"] for alt in data.get("alternates", []))]
        return [parse_trip(trip) for trip in trips]
