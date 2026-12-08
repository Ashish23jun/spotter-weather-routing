"""Tests for the corridor heatmap grid (design doc §6.7)."""

import pytest

from modules.shared.geo import LatLon, cumulative_miles, haversine_mi, point_at
from modules.trips.heatmap import (
    ALLOWED_STEPS_DEG,
    MIN_RADIUS_MI,
    build_grid,
    corridor_nodes,
    corridor_radius_mi,
    sample_spacing_mi,
    validate_nodes,
)

# Rough Chicago → Denver line and a slightly different alternate.
CHI_DEN = [LatLon(41.88, -87.63), LatLon(41.0, -96.0), LatLon(39.74, -104.99)]
CHI_DEN_ALT = [LatLon(41.88, -87.63), LatLon(40.0, -95.0), LatLon(39.74, -104.99)]
# Coast to coast.
LA_NY = [LatLon(34.05, -118.24), LatLon(35.0, -97.0), LatLon(40.71, -74.0)]


def test_radius_grows_with_step() -> None:
    assert corridor_radius_mi(0.1) == MIN_RADIUS_MI
    assert corridor_radius_mi(1.0) == pytest.approx(1.5 * 69.0934)


def test_every_node_is_within_the_corridor_and_nothing_inside_is_missed() -> None:
    step = 0.5
    radius = corridor_radius_mi(step)
    cum = cumulative_miles(CHI_DEN)
    dense = [point_at(CHI_DEN, cum, cum[-1] * k / 2000) for k in range(2001)]  # every ~0.5 mi

    def distance_to_route(node: LatLon) -> float:
        return min(haversine_mi(node, p) for p in dense)

    found = corridor_nodes([CHI_DEN], step)
    outer = radius + sample_spacing_mi(step) / 2
    for i, j in found:
        assert distance_to_route(LatLon(j * step, i * step)) <= outer + 0.5
    # Completeness: every lattice node within the radius of the route is included.
    checked = 0
    for j in range(int(36 / step), int(46 / step)):
        for i in range(int(-108 / step), int(-84 / step)):
            if distance_to_route(LatLon(j * step, i * step)) <= radius:
                assert (i, j) in found
                checked += 1
    assert checked > 50


def test_corridor_reaches_both_ends() -> None:
    grid = build_grid([CHI_DEN], max_nodes=500)
    lons = [lon for lon, _ in grid.nodes]
    assert min(lons) <= -104.99 + 0.5
    assert max(lons) >= -87.63 - 0.5


def test_picks_finest_step_within_budget() -> None:
    grid = build_grid([CHI_DEN, CHI_DEN_ALT], max_nodes=500)
    assert len(grid.nodes) <= 500
    finer = [s for s in ALLOWED_STEPS_DEG if s < grid.step_deg]
    for step in finer:
        assert len(corridor_nodes([CHI_DEN, CHI_DEN_ALT], step)) > 500


def test_coast_to_coast_fits_budget() -> None:
    grid = build_grid([LA_NY], max_nodes=500)
    assert 0 < len(grid.nodes) <= 500
    assert grid.step_deg >= 0.25


def test_overlapping_routes_share_nodes() -> None:
    single = corridor_nodes([CHI_DEN], 0.5)
    double = corridor_nodes([CHI_DEN, CHI_DEN], 0.5)
    assert single == double


def test_nodes_are_on_the_global_lattice_and_sorted() -> None:
    grid = build_grid([CHI_DEN], max_nodes=500)
    assert list(grid.nodes) == sorted(grid.nodes)
    for lon, lat in grid.nodes:
        assert abs(lon / grid.step_deg - round(lon / grid.step_deg)) < 1e-6
        assert abs(lat / grid.step_deg - round(lat / grid.step_deg)) < 1e-6


def test_grid_is_deterministic() -> None:
    assert build_grid([CHI_DEN], 500) == build_grid([CHI_DEN], 500)


def test_never_truncates_when_budget_is_impossible() -> None:
    with pytest.raises(ValueError, match="coarsest"):
        build_grid([LA_NY], max_nodes=3)


@pytest.mark.parametrize(
    ("routes", "max_nodes", "message"), [([], 10, "at least one"), ([CHI_DEN], 0, "positive")]
)
def test_build_grid_validates(routes: list[list[LatLon]], max_nodes: int, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        build_grid(routes, max_nodes)


# --- validate_nodes (stateless heatmap endpoint, D-13) ---------------------------------------


def test_validate_accepts_grid_output() -> None:
    grid = build_grid([CHI_DEN], max_nodes=500)
    nodes = [list(n) for n in grid.nodes]
    assert validate_nodes(grid.step_deg, nodes, 500) == list(grid.nodes)


@pytest.mark.parametrize(
    ("step", "nodes", "message"),
    [
        (0.3, [[-90.0, 40.0]], "step_deg"),
        (0.5, [], "between 1 and"),
        (0.5, [[-90.0, 40.0]] * 3, "between 1 and"),  # over max_nodes=2
        (0.5, [[-90.0]], r"\[lon, lat\]"),
        (0.5, [[-90.1, 40.0]], "lattice"),
        (0.5, [[10.0, 86.0]], "outside the map"),
        (0.5, [[180.5, 50.0]], "outside the map"),
        (0.5, [[-90.0, 40.0], [-90.0, 40.0]], "duplicate"),
    ],
)
def test_validate_rejects_bad_nodes(step: float, nodes: list[list[float]], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        validate_nodes(step, nodes, max_nodes=2)
