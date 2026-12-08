"""Tests for checkpoint sampling and coverage (design doc §6.2)."""

import itertools

import pytest

from modules.shared.geo import LatLon
from modules.trips.checkpoints import RouteTrack, checkpoint_miles, sample_checkpoints


def straight_track(length_mi: float, mph: float = 60) -> RouteTrack:
    """A north-bound track with a vertex every mile and constant speed."""
    n = int(length_mi)
    miles = [float(i) for i in range(n + 1)]
    if miles[-1] < length_mi:
        miles.append(length_mi)
    points = [LatLon(30 + m / 69.0934, -100) for m in miles]
    drive_s = [m / mph * 3600 for m in miles]
    return RouteTrack(points, miles, drive_s)


@pytest.mark.parametrize(
    ("length", "interval", "expected"),
    [
        (100, 25, [0, 25, 50, 75, 100]),  # exact multiple: destination is the last mark
        (110, 25, [0, 25, 50, 75, 100, 110]),
        (100.05, 25, [0, 25, 50, 75, 100.05]),  # mark at 100 merged into the destination
        (100.2, 25, [0, 25, 50, 75, 100, 100.2]),
        (8, 10, [0, 8]),  # shorter than one interval: origin + destination
        (0.05, 10, [0, 0.05]),  # very short trip keeps both ends
    ],
)
def test_checkpoint_miles(length: float, interval: float, expected: list[float]) -> None:
    assert checkpoint_miles(length, interval) == pytest.approx(expected)


@pytest.mark.parametrize(("length", "interval"), [(0, 10), (10, 0), (10, -5)])
def test_checkpoint_miles_validates(length: float, interval: float) -> None:
    with pytest.raises(ValueError, match="positive"):
        checkpoint_miles(length, interval)


@pytest.mark.parametrize("interval", [10, 25, 50])
@pytest.mark.parametrize("length", [7.3, 100, 137.6, 1004.2])
def test_coverage_partitions_the_route(length: float, interval: int) -> None:
    cps = sample_checkpoints(straight_track(length), interval)
    assert cps[0].coverage_start_mi == 0
    assert cps[-1].coverage_end_mi == pytest.approx(length)
    for a, b in itertools.pairwise(cps):
        assert a.coverage_end_mi == pytest.approx(b.coverage_start_mi)  # no gaps or overlaps
    assert sum(cp.coverage_mi for cp in cps) == pytest.approx(length)


def test_coverage_is_half_way_to_neighbours() -> None:
    cps = sample_checkpoints(straight_track(110), 25)
    assert [(cp.coverage_start_mi, cp.coverage_end_mi) for cp in cps] == [
        (0, 12.5), (12.5, 37.5), (37.5, 62.5), (62.5, 87.5), (87.5, 105), (105, 110),
    ]  # fmt: skip


def test_checkpoints_have_positions_and_increasing_drive_time() -> None:
    cps = sample_checkpoints(straight_track(100, mph=50), 25)
    assert [cp.seq for cp in cps] == [0, 1, 2, 3, 4]
    assert cps[0].position == LatLon(30, -100)
    assert cps[2].position.lat == pytest.approx(30 + 50 / 69.0934)
    assert [cp.drive_s for cp in cps] == pytest.approx([0, 1800, 3600, 5400, 7200])


def test_drive_time_follows_uneven_speeds() -> None:
    # First 10 mi at 30 mph (20 min), next 10 mi at 60 mph (10 min).
    pts = [LatLon(30, -100), LatLon(30.1447, -100), LatLon(30.2894, -100)]
    track = RouteTrack(pts, [0, 10, 20], [0, 1200, 1800])
    cps = sample_checkpoints(track, 10)
    assert [cp.drive_s for cp in cps] == [0, 1200, 1800]
    assert track.drive_s_at_mile(15) == 1500
    assert track.mile_at_drive_s(1500) == 15


@pytest.mark.parametrize(
    ("points", "miles", "drive_s", "message"),
    [
        ([LatLon(0, 0)], [0], [0], "two points"),
        ([LatLon(0, 0), LatLon(0, 0)], [0, 0], [0, 0], "zero length"),
        ([LatLon(0, 0), LatLon(1, 0)], [0, 69], [0], "same length"),
        ([LatLon(0, 0), LatLon(1, 0), LatLon(2, 0)], [0, 70, 69], [0, 1, 2], "non-decreasing"),
        ([LatLon(0, 0), LatLon(1, 0), LatLon(2, 0)], [0, 69, 138], [0, 5, 2], "non-decreasing"),
    ],
)
def test_route_track_validates(
    points: list[LatLon], miles: list[float], drive_s: list[float], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        RouteTrack(points, miles, drive_s)
