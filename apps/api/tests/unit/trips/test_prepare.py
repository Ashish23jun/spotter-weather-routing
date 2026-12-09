import pickle

from modules.routing.types import RawRoute
from modules.shared.geo import LatLon
from modules.trips.service import _prepare


def _route(end_lon: float = -99.0) -> RawRoute:
    points = tuple(LatLon(40.0, -100.0 + i * (end_lon + 100.0) / 50) for i in range(51))
    return RawRoute(points, (60.0,) * 50, via="I 80", provider="test")


def test_prepared_route_is_reused_for_the_same_route() -> None:
    # The routing cache hands back an equal copy of a route on every plan: its miles, driving
    # time and simplified geometry are worked out once.
    first = _prepare(_route(), 65)
    again = _prepare(pickle.loads(pickle.dumps(_route())), 65)
    assert again is first
    assert first.keep == [0, 50]  # a straight line keeps its ends
    assert first.track.miles[-1] > 0


def test_a_different_route_is_prepared_afresh() -> None:
    assert _prepare(_route(-98.0), 65) is not _prepare(_route(), 65)
    assert _prepare(_route(), 50) is not _prepare(_route(), 65)
