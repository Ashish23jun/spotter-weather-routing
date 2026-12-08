"""Risk-coloured polyline pieces for the map (design doc FR-7)."""

from itertools import pairwise

import pytest

from modules.risk.rules import RiskLevel
from modules.shared.geo import LatLon, cumulative_miles
from modules.trips.segments import risk_segments, slice_polyline
from tests.helpers import line

POINTS = line(LatLon(40.0, -100.0), 90, 100, 10)  # a vertex every 10 miles
MILES = cumulative_miles(POINTS)


def test_slice_interpolates_its_ends_and_keeps_inner_vertices() -> None:
    piece = slice_polyline(POINTS, MILES, 15, 35)
    assert len(piece) == 4  # 15, 20, 30, 35
    assert cumulative_miles(piece)[-1] == pytest.approx(20, rel=1e-3)


def test_slice_rejects_reversed_range() -> None:
    with pytest.raises(ValueError, match="end_mi"):
        slice_polyline(POINTS, MILES, 30, 20)


def test_adjacent_equal_levels_merge_and_pieces_meet() -> None:
    ranges = [
        (0, 25, RiskLevel.LOW),
        (25, 50, RiskLevel.LOW),
        (50, 75, RiskLevel.HIGH),
        (75, MILES[-1], RiskLevel.LOW),
    ]
    segments = risk_segments(POINTS, MILES, ranges)
    assert [s.level for s in segments] == [RiskLevel.LOW, RiskLevel.HIGH, RiskLevel.LOW]
    for a, b in pairwise(segments):
        assert a.points[-1] == b.points[0]  # no gaps in the drawn line
    total = sum(cumulative_miles(s.points)[-1] for s in segments)
    assert total == pytest.approx(MILES[-1], rel=1e-3)
