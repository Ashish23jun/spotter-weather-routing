"""OSRM ``driving`` profile (car network, no truck restrictions). Fallback and long trips."""

from __future__ import annotations

from itertools import pairwise
from typing import Any

from core.http import HttpClient, UpstreamRejectedError, UpstreamUnavailableError
from modules.routing.names import latin_name, road_label, top_roads
from modules.routing.types import NoRouteError, RawRoute
from modules.shared.geo import LatLon, decode_polyline, haversine_mi

_NO_ROUTE_CODES = frozenset({"NoRoute", "NoSegment", "NoMatch"})
# OSRM moves each point to the nearest road it can route between, however far: New York, from
# London, lands on the coast of Portugal. Further than this, the trip has no road route.
MAX_SNAP_M = 5000


def main_roads(route: dict[str, Any], top: int = 2) -> str:
    """The longest roads by distance, named readably (`modules.routing.names`)."""
    steps = [step for leg in route.get("legs", []) for step in leg.get("steps") or []]
    if steps:
        return top_roads(
            (road_label(step.get("name"), step.get("ref")), float(step.get("distance", 0)))
            for step in steps
        )
    # No steps: the legs' summaries, which list each leg's main roads (names only).
    names: list[str] = []
    for leg in route.get("legs", []):
        for name in (leg.get("summary") or "").split(","):
            label = latin_name(name)
            if label and label not in names:
                names.append(label)
    return " / ".join(names[:top])


def parse_route(route: dict[str, Any]) -> RawRoute:
    points = decode_polyline(route["geometry"], precision=6)
    durations: list[float] = []
    for leg in route.get("legs", []):
        durations.extend(float(d) for d in (leg.get("annotation") or {}).get("duration", []))
    if len(durations) != len(points) - 1:
        # Annotations missing or misaligned: spread the total time by distance instead.
        lengths = [haversine_mi(a, b) for a, b in pairwise(points)]
        total = sum(lengths) or 1.0
        durations = [float(route["duration"]) * length / total for length in lengths]
    return RawRoute(tuple(points), tuple(durations), main_roads(route), "osrm")


class OsrmProvider:
    name = "osrm"
    truck_aware = False

    def __init__(self, client: HttpClient) -> None:
        self._client = client

    def routes(
        self,
        origin: LatLon,
        destination: LatLon,
        *,
        gross_weight_lb: float,  # OSRM has no vehicle weight
        via: LatLon | None = None,
        alternates: int = 0,
    ) -> list[RawRoute]:
        stops = [origin, *([via] if via else []), destination]
        coords = ";".join(f"{p.lon:.6f},{p.lat:.6f}" for p in stops)
        params = {
            "overview": "full",
            "geometries": "polyline6",
            "annotations": "duration,distance",
            "steps": "true",  # road names and numbers, for the "via" label
            "alternatives": str(alternates) if via is None and alternates else "false",
        }
        if via is not None:
            params["continue_straight"] = "true"
        try:
            data = self._client.get_json(f"/route/v1/driving/{coords}", params)
        except UpstreamRejectedError as exc:
            body = exc.body if isinstance(exc.body, dict) else {}
            if body.get("code") in _NO_ROUTE_CODES:
                raise NoRouteError(body.get("message", "no route")) from exc
            raise UpstreamUnavailableError("OSRM routing", str(body.get("code", ""))) from exc
        if data.get("code") != "Ok" or not data.get("routes"):
            raise NoRouteError(data.get("message", "no route"))
        for waypoint in data.get("waypoints", []):
            moved = float(waypoint.get("distance", 0))
            if moved > MAX_SNAP_M:
                raise NoRouteError(f"a point is {moved / 1000:,.0f} km from a connected road")
        return [parse_route(route) for route in data["routes"]]
