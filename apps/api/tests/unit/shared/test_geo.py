import itertools
import pickle

import pytest

from modules.shared.geo import (
    LatLon,
    bearing_deg,
    cumulative_miles,
    decode_polyline,
    destination,
    haversine_mi,
    locate,
    point_at,
    segment_miles,
    simplify,
    value_at,
)

CHICAGO = LatLon(41.8781, -87.6298)
DENVER = LatLon(39.7392, -104.9903)


def test_haversine_known_distance() -> None:
    # Great-circle Chicago–Denver is ~920 mi.
    assert haversine_mi(CHICAGO, DENVER) == pytest.approx(920, abs=5)


def test_haversine_zero_and_symmetric() -> None:
    assert haversine_mi(CHICAGO, CHICAGO) == 0
    assert haversine_mi(CHICAGO, DENVER) == pytest.approx(haversine_mi(DENVER, CHICAGO))


def test_one_degree_of_latitude_is_about_69_miles() -> None:
    assert haversine_mi(LatLon(40, -100), LatLon(41, -100)) == pytest.approx(69.09, abs=0.05)


def test_cumulative_miles() -> None:
    pts = [LatLon(40, -100), LatLon(41, -100), LatLon(42, -100)]
    cum = cumulative_miles(pts)
    assert cum[0] == 0
    assert cum[2] == pytest.approx(2 * cum[1])
    assert cumulative_miles([]) == []


def test_segment_miles_is_haversine_for_every_segment() -> None:
    # Inlined for speed; it must give exactly the same distances as haversine_mi.
    pts = [CHICAGO, LatLon(41.5, -90.2), LatLon(40.8, -96.7), DENVER, DENVER]
    assert segment_miles(pts) == [haversine_mi(a, b) for a, b in itertools.pairwise(pts)]
    assert segment_miles([CHICAGO]) == segment_miles([]) == []


def test_latlon_pickles_to_an_equal_point() -> None:
    # Routes are cached pickled; LatLon pickles compactly, as its constructor call.
    points = [CHICAGO, DENVER, LatLon(-33.8688, 151.2093)]
    assert pickle.loads(pickle.dumps(points)) == points


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (-5.0, (0, 0.0)),  # clamped to start
        (0.0, (0, 0.0)),
        (5.0, (0, 0.5)),
        (10.0, (1, 0.0)),  # exactly on a vertex: start of next segment
        (15.0, (1, 0.5)),
        (20.0, (1, 1.0)),
        (99.0, (1, 1.0)),  # clamped to end
    ],
)
def test_locate(value: float, expected: tuple[int, float]) -> None:
    assert locate([0.0, 10.0, 20.0], value) == expected


def test_locate_skips_zero_length_segments() -> None:
    # Duplicate vertex at 10 mi: value 10 lands on the later segment.
    assert locate([0.0, 10.0, 10.0, 20.0], 10.0) == (2, 0.0)


def test_locate_needs_two_values() -> None:
    with pytest.raises(ValueError, match="two"):
        locate([0.0], 0.0)


def test_point_at_and_value_at_interpolate() -> None:
    pts = [LatLon(40, -100), LatLon(42, -100)]
    cum = [0.0, 100.0]
    assert point_at(pts, cum, 25) == LatLon(40.5, -100)
    assert value_at([0.0, 3600.0], cum, 50) == 1800


def test_bearing_cardinal_directions() -> None:
    origin = LatLon(40, -100)
    assert bearing_deg(origin, LatLon(41, -100)) == pytest.approx(0, abs=0.01)
    assert bearing_deg(origin, LatLon(40, -99)) == pytest.approx(90, abs=0.5)
    assert bearing_deg(origin, LatLon(39, -100)) == pytest.approx(180, abs=0.01)


def test_destination_round_trip() -> None:
    target = destination(CHICAGO, 270, 100)
    assert haversine_mi(CHICAGO, target) == pytest.approx(100, rel=1e-6)
    assert bearing_deg(CHICAGO, target) == pytest.approx(270, abs=0.5)


def test_decode_polyline_reference_example() -> None:
    # Reference example from Google's polyline algorithm documentation (precision 5).
    pts = decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@", precision=5)
    assert [(p.lat, p.lon) for p in pts] == [
        (38.5, -120.2),
        (40.7, -120.95),
        (43.252, -126.453),
    ]


def test_decode_polyline_rejects_truncated_input() -> None:
    with pytest.raises(ValueError, match="truncated"):
        decode_polyline("_p~iF~ps|U_", precision=5)


def test_simplify_drops_collinear_points_and_keeps_corners() -> None:
    line = [LatLon(40, -100 + i * 0.01) for i in range(50)]
    corner = [LatLon(40 + i * 0.01, line[-1].lon) for i in range(1, 50)]
    kept = simplify(line + corner, tolerance_mi=0.01)
    assert kept == [0, 49, 98]


def test_simplify_keeps_small_inputs() -> None:
    assert simplify([], 1) == []
    assert simplify([CHICAGO, DENVER], 1) == [0, 1]


def test_simplify_respects_tolerance() -> None:
    zigzag = [LatLon(40 + (0.001 if i % 2 else 0), -100 + i * 0.01) for i in range(20)]
    assert len(simplify(zigzag, tolerance_mi=1)) == 2  # 0.07 mi wiggle < 1 mi
    assert len(simplify(zigzag, tolerance_mi=0.01)) == 20
