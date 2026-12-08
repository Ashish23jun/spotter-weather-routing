"""Distinct-route selection (design doc §6.6)."""

from __future__ import annotations

import pytest

from modules.routing.alternates import (
    MAX_TIME_RATIO,
    is_distinct,
    overlap,
    select_distinct,
    via_candidates,
)
from modules.shared.geo import LatLon, bearing_deg, haversine_mi
from tests.helpers import line, raw_route

START = LatLon(40.0, -100.0)
EAST = line(START, 90, 100, 50)
NORTH_EAST = line(START, 45, 100, 50)


def test_overlap_is_one_for_identical_and_zero_for_disjoint() -> None:
    assert overlap(EAST, EAST) == pytest.approx(1.0)
    far = line(LatLon(45.0, -100.0), 90, 100, 50)
    assert overlap(EAST, far) == 0.0


def test_overlap_is_symmetric_for_a_shared_prefix() -> None:
    half = EAST[:26]  # the first 50 miles of EAST
    assert overlap(EAST, half) == pytest.approx(1.0, abs=0.05)  # half lies entirely on EAST
    assert overlap(half, EAST) == overlap(EAST, half)


def test_select_distinct_drops_near_duplicates() -> None:
    a, a_copy, b = raw_route(EAST), raw_route(EAST), raw_route(NORTH_EAST)
    assert select_distinct([a, a_copy, b]) == [a, b]


def test_select_distinct_drops_routes_much_slower_than_the_fastest() -> None:
    fast = raw_route(EAST, mph=60)
    slow = raw_route(NORTH_EAST, mph=60 / (MAX_TIME_RATIO + 0.1))
    assert select_distinct([fast, slow]) == [fast]
    # Order does not matter: a later, faster route evicts an earlier slow one.
    assert select_distinct([slow, fast]) == [fast]


def test_is_distinct_accepts_anything_when_nothing_is_kept() -> None:
    assert is_distinct(raw_route(EAST), [])


def test_via_candidates_sit_either_side_of_the_midpoint() -> None:
    dest = EAST[-1]
    vias = via_candidates(START, dest, EAST)
    assert len(vias) == 4
    middle = EAST[25]
    trip = haversine_mi(START, dest)
    for via, expected in zip(vias, (0.15, 0.15, 0.25, 0.25), strict=True):
        assert haversine_mi(middle, via) == pytest.approx(expected * trip, rel=0.02)
    # Positive offsets go right of travel (south for an eastbound trip), negative left.
    assert vias[0].lat < middle.lat < vias[1].lat
    assert bearing_deg(middle, vias[0]) == pytest.approx(180, abs=2)
