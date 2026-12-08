"""Corridor heatmap grid. Design doc §6.7.

Nodes lie on a *global* lattice (multiples of ``step`` degrees) so repeated searches hit the
forecast cache. The step is the smallest allowed one that keeps the node count within budget;
the corridor radius grows with the step so coarse grids still form a continuous band.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from modules.shared.geo import MILES_PER_DEG_LAT, LatLon, cumulative_miles, haversine_mi, point_at

ALLOWED_STEPS_DEG = (0.1, 0.2, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0)
MIN_RADIUS_MI = 30.0
RADIUS_STEPS = 1.5  # corridor radius is at least 1.5 lattice steps
# The whole world, short of the poles: Web Mercator maps stop at ±85°, and no road goes further.
MAX_ABS_LAT = 85.0
_ON_LATTICE_TOLERANCE = 1e-6

Node = tuple[float, float]  # (lon, lat), the order MapLibre/GeoJSON use


@dataclass(frozen=True, slots=True)
class HeatmapGrid:
    step_deg: float
    radius_mi: float
    nodes: tuple[Node, ...]


def corridor_radius_mi(step_deg: float) -> float:
    return max(MIN_RADIUS_MI, RADIUS_STEPS * step_deg * MILES_PER_DEG_LAT)


def sample_spacing_mi(step_deg: float) -> float:
    """Distance between route samples used to find corridor nodes."""
    return min(corridor_radius_mi(step_deg), step_deg * MILES_PER_DEG_LAT) / 2


def _resample(route: Sequence[LatLon], spacing_mi: float) -> list[LatLon]:
    if len(route) < 2:
        return list(route)
    cum = cumulative_miles(route)
    total = cum[-1]
    if total == 0:
        return [route[0]]
    count = max(1, math.ceil(total / spacing_mi))
    return [point_at(route, cum, total * k / count) for k in range(count + 1)]


def _valid(lon: float, lat: float) -> bool:
    # A corridor near the 180th meridian is cut there rather than wrapped to the far side of
    # the map; roads barely cross it.
    return -180.0 <= lon <= 180.0 and abs(lat) <= MAX_ABS_LAT


def corridor_nodes(routes: Iterable[Sequence[LatLon]], step_deg: float) -> set[tuple[int, int]]:
    """Lattice indices ``(i, j)`` (lon = i·step, lat = j·step) within the corridor radius.

    Every node within ``radius`` of the route is included: any route point lies within
    ``spacing / 2`` of a sample, so testing against ``radius + spacing / 2`` cannot miss it.
    """
    spacing = sample_spacing_mi(step_deg)
    radius = corridor_radius_mi(step_deg) + spacing / 2
    found: set[tuple[int, int]] = set()
    for route in routes:
        for p in _resample(route, spacing):
            d_lat = radius / MILES_PER_DEG_LAT
            d_lon = radius / (MILES_PER_DEG_LAT * max(0.1, math.cos(math.radians(p.lat))))
            for j in range(
                math.ceil((p.lat - d_lat) / step_deg), math.floor((p.lat + d_lat) / step_deg) + 1
            ):
                for i in range(
                    math.ceil((p.lon - d_lon) / step_deg),
                    math.floor((p.lon + d_lon) / step_deg) + 1,
                ):
                    if (i, j) in found or not _valid(i * step_deg, j * step_deg):
                        continue
                    if haversine_mi(p, LatLon(j * step_deg, i * step_deg)) <= radius:
                        found.add((i, j))
    return found


def _estimate_nodes(routes: Sequence[Sequence[LatLon]], step_deg: float) -> float:
    """Upper-bound estimate (band area / cell area) used to skip hopeless fine steps."""
    length = sum(cumulative_miles(r)[-1] for r in routes if len(r) >= 2)
    radius = corridor_radius_mi(step_deg)
    cell_mi = step_deg * MILES_PER_DEG_LAT
    return (length * 2 * radius + math.pi * radius**2) / (cell_mi * cell_mi * 0.75)


def build_grid(routes: Sequence[Sequence[LatLon]], max_nodes: int) -> HeatmapGrid:
    """Choose the finest allowed step whose corridor fits in ``max_nodes``.

    Nodes are never truncated: dropping some would silently blank part of the corridor.
    """
    if max_nodes < 1:
        raise ValueError("max_nodes must be positive")
    if not routes or all(len(r) == 0 for r in routes):
        raise ValueError("need at least one route")
    for step in ALLOWED_STEPS_DEG:
        # Routes overlap, so the estimate is generous; only skip steps far beyond budget.
        if _estimate_nodes(routes, step) > 4 * max_nodes:
            continue
        indices = corridor_nodes(routes, step)
        if len(indices) <= max_nodes:
            nodes = sorted((round(i * step, 4), round(j * step, 4)) for i, j in indices)
            return HeatmapGrid(step, corridor_radius_mi(step), tuple(nodes))
    raise ValueError(f"corridor needs more than {max_nodes} nodes even at the coarsest step")


def validate_nodes(step_deg: float, nodes: Sequence[Sequence[float]], max_nodes: int) -> list[Node]:
    """Check client-supplied grid nodes (stateless heatmap endpoint, D-13)."""
    if step_deg not in ALLOWED_STEPS_DEG:
        raise ValueError(f"step_deg must be one of {ALLOWED_STEPS_DEG}")
    if not 1 <= len(nodes) <= max_nodes:
        raise ValueError(f"nodes must contain between 1 and {max_nodes} points")
    clean: list[Node] = []
    seen: set[Node] = set()
    for node in nodes:
        if len(node) != 2:
            raise ValueError("each node must be [lon, lat]")
        lon, lat = float(node[0]), float(node[1])
        if not _valid(lon, lat):
            raise ValueError(f"node {lon},{lat} is outside the map")
        for value in (lon, lat):
            if abs(value / step_deg - round(value / step_deg)) > _ON_LATTICE_TOLERANCE:
                raise ValueError(f"node {lon},{lat} is not on the {step_deg}° lattice")
        key = (round(lon, 4), round(lat, 4))
        if key in seen:
            raise ValueError(f"duplicate node {lon},{lat}")
        seen.add(key)
        clean.append(key)
    return clean
