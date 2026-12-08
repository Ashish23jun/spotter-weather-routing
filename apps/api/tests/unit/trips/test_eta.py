"""Tests for the HOS model (design doc §6.3) and the truck speed cap (§6.1)."""

import itertools

import pytest

from modules.trips.eta import (
    HOUR,
    NO_HOS,
    HosPolicy,
    HosStop,
    StopType,
    cap_segment_seconds,
    cumulative,
    elapsed_seconds,
    hos_stops,
)

H = HOUR


@pytest.mark.parametrize(
    ("drive_h", "elapsed_h"),
    [
        (0, 0),
        (1, 1),
        (8, 8),  # arriving exactly at 8 h: break not yet taken
        (8 + 1 / 3600, 8.5 + 1 / 3600),  # one second later: 30-min break included
        (10, 10.5),
        (11, 11.5),  # end of shift: rest not yet taken
        (11 + 1 / 3600, 21.5 + 1 / 3600),  # next shift: 11 + 0.5 + 10
        (19, 29.5),  # 21.5 + 8
        (19.5, 30.5),  # 21.5 + 8.5 + 0.5 break
        (22, 33.0),  # end of 2nd shift: 21.5 + 11.5
        (30, 51.0),  # exactly 8 h into the 3rd shift: 2 × 21.5 + 8, break not yet due
        (33.5, 65.0),  # 0.5 h into the 4th shift: 3 × 21.5 + 0.5
    ],
)
def test_elapsed_seconds(drive_h: float, elapsed_h: float) -> None:
    assert elapsed_seconds(drive_h * H) == pytest.approx(elapsed_h * H)


def test_elapsed_is_strictly_increasing() -> None:
    samples = [elapsed_seconds(s * 60.0) for s in range(0, 60 * 60)]
    assert all(b > a for a, b in itertools.pairwise(samples))


def test_hos_disabled_is_identity() -> None:
    assert elapsed_seconds(30 * H, NO_HOS) == 30 * H
    assert hos_stops(30 * H, NO_HOS) == []


def test_elapsed_rejects_negative() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        elapsed_seconds(-1)


def test_no_stops_for_short_trip() -> None:
    assert hos_stops(8 * H) == []  # exactly 8 h: arrive before the break is due


def test_single_break() -> None:
    assert hos_stops(9 * H) == [HosStop(StopType.BREAK, 8 * H, 8 * H, 8.5 * H)]


def test_no_rest_when_arriving_at_end_of_shift() -> None:
    stops = hos_stops(11 * H)
    assert [s.type for s in stops] == [StopType.BREAK]


def test_two_and_a_half_shifts() -> None:
    stops = hos_stops(25 * H)
    assert [(s.type, s.drive_s / H, s.start_s / H, s.end_s / H) for s in stops] == [
        (StopType.BREAK, 8, 8, 8.5),
        (StopType.REST, 11, 11.5, 21.5),
        (StopType.BREAK, 19, 29.5, 30),
        (StopType.REST, 22, 33, 43),
    ]
    # Arrival is after the last stop ends and agrees with elapsed_seconds.
    assert elapsed_seconds(25 * H) == pytest.approx(46 * H)
    assert stops[-1].end_s < elapsed_seconds(25 * H)


def test_stops_are_consistent_with_elapsed_time() -> None:
    for stop in hos_stops(40 * H):
        assert elapsed_seconds(stop.drive_s) == pytest.approx(stop.start_s)
        assert elapsed_seconds(stop.drive_s + 1) == pytest.approx(stop.end_s + 1)


def test_custom_policy() -> None:
    policy = HosPolicy(max_driving_s=2 * H, break_after_s=1 * H, break_s=0.25 * H, rest_s=1 * H)
    assert elapsed_seconds(3 * H, policy) == pytest.approx((2 + 0.25 + 1) * H + 1 * H)


def test_speed_cap_slows_only_fast_segments() -> None:
    # 65 mi in 30 min (130 mph) is capped to 1 h; 10 mi in 15 min (40 mph) is untouched.
    assert cap_segment_seconds([65, 10], [1800, 900], max_mph=65) == [3600, 900]


@pytest.mark.parametrize(
    ("miles", "seconds", "mph", "message"),
    [([1], [1, 2], 65, "same length"), ([1], [1], 0, "positive")],
)
def test_speed_cap_validates(
    miles: list[float], seconds: list[float], mph: float, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        cap_segment_seconds(miles, seconds, mph)


def test_cumulative() -> None:
    assert cumulative([1, 2, 3]) == [0, 1, 3, 6]
    assert cumulative([]) == [0]
