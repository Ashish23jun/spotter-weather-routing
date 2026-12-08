"""Tests for design doc §6.5: every ranking criterion, its precision, and the verdicts."""

import pytest

from modules.risk.recommend import (
    CoveredLevel,
    Criterion,
    RouteMetrics,
    Verdict,
    compute_metrics,
    format_duration,
    recommend,
)
from modules.risk.rules import RiskLevel

L, M, H, S, N = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)
HOUR = 3600


def route(
    route_id: str,
    *,
    no_travel: float = 0,
    severe: float = 0,
    high: float = 0,
    moderate: float = 0,
    low: float = 100,
    hours: float = 10,
) -> RouteMetrics:
    covered = [
        CoveredLevel(level, miles)
        for level, miles in ((N, no_travel), (S, severe), (H, high), (M, moderate), (L, low))
        if miles > 0
    ]
    distance = sum(c.miles for c in covered)
    return compute_metrics(route_id, distance, int(hours * HOUR), covered)


# --- metrics ---------------------------------------------------------------------------------


def test_metrics_sum_miles_and_weight_average_by_distance() -> None:
    m = compute_metrics(
        "A", 100, 36_000, [CoveredLevel(L, 50), CoveredLevel(H, 25), CoveredLevel(S, 25)]
    )
    assert m.miles_by_level == {L: 50, M: 0, H: 25, S: 25, N: 0}
    assert m.avg_risk == pytest.approx((0 * 50 + 2 * 25 + 3 * 25) / 100)
    assert m.max_level == S


def test_average_is_distance_weighted_not_checkpoint_weighted() -> None:
    # One long Low stretch and two short High checkpoints: the average stays low.
    m = compute_metrics("A", 100, 0, [CoveredLevel(L, 90), CoveredLevel(H, 5), CoveredLevel(H, 5)])
    assert m.avg_risk == 0.2


def test_metrics_round_to_displayed_precision() -> None:
    m = compute_metrics("A", 3, 0, [CoveredLevel(L, 1.04), CoveredLevel(M, 1.96)])
    assert m.miles(L) == 1.0
    assert m.miles(M) == 2.0
    assert m.avg_risk == 0.65  # 1.96 / 3 = 0.6533


@pytest.mark.parametrize(
    ("distance", "covered", "message"),
    [(0, [CoveredLevel(L, 1)], "positive"), (10, [], "at least one")],
)
def test_metrics_reject_invalid_input(
    distance: float, covered: list[CoveredLevel], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        compute_metrics("A", distance, 0, covered)


# --- ranking order ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("better", "worse", "criterion"),
    [
        # Rule 0 (D-6): any No Travel loses to a route with lots of Severe.
        (route("A", severe=80, low=20), route("B", no_travel=1, low=99), Criterion.NO_TRAVEL_MILES),
        # Rule 1: Severe beats High miles, avg risk and time.
        (
            route("A", high=90, low=10, hours=20),
            route("B", severe=5, low=95, hours=5),
            Criterion.SEVERE_MILES,
        ),
        # Rule 2: High miles beat average risk and time.
        (
            route("A", moderate=100, low=0, hours=20),
            route("B", high=10, low=90, hours=5),
            Criterion.HIGH_MILES,
        ),
        # Rule 3: lower average risk beats travel time.
        (
            route("A", moderate=10, low=90, hours=20),
            route("B", moderate=20, low=80, hours=5),
            Criterion.AVG_RISK,
        ),
        # Rule 4: equal risk → faster wins.
        (route("A", hours=9), route("B", hours=10), Criterion.TOTAL_TIME),
        # Rule 5: equal risk and time → shorter wins.
        (route("A", low=99), route("B", low=100), Criterion.DISTANCE),
    ],
)
def test_each_criterion_decides_in_order(
    better: RouteMetrics, worse: RouteMetrics, criterion: Criterion
) -> None:
    for order in ([better, worse], [worse, better]):
        result = recommend(order)
        assert result.route_id == better.route_id
        assert result.ranking == (better.route_id, worse.route_id)
        assert result.criterion == criterion
        assert result.runner_up_id == worse.route_id


def test_invisible_average_difference_falls_through_to_time() -> None:
    # 0.651 vs 0.654 both display as 0.65, so travel time decides (D-7).
    a = compute_metrics("A", 1000, 20 * HOUR, [CoveredLevel(M, 651), CoveredLevel(L, 349)])
    b = compute_metrics("B", 1000, 15 * HOUR, [CoveredLevel(M, 654), CoveredLevel(L, 346)])
    assert a.avg_risk == b.avg_risk == 0.65
    result = recommend([a, b])
    assert result.route_id == "B"
    assert result.criterion == Criterion.TOTAL_TIME


def test_sub_tenth_mile_severe_difference_is_a_tie() -> None:
    a = compute_metrics("A", 100, 20 * HOUR, [CoveredLevel(S, 10.02), CoveredLevel(L, 89.98)])
    b = compute_metrics("B", 100, 10 * HOUR, [CoveredLevel(S, 9.98), CoveredLevel(L, 90.02)])
    assert recommend([a, b]).route_id == "B"  # both show 10.0 Severe miles; B is faster


def test_three_routes_full_ranking() -> None:
    a = route("A", high=10, low=90)
    b = route("B", severe=5, low=95)
    c = route("C", low=100, hours=12)
    result = recommend([a, b, c])
    assert result.ranking == ("C", "A", "B")
    assert result.criterion == Criterion.HIGH_MILES  # C vs runner-up A


def test_identical_routes_tie_break_by_id() -> None:
    result = recommend([route("B"), route("A")])
    assert result.route_id == "A"
    assert result.criterion == Criterion.IDENTICAL
    assert result.reason == "Identical risk, time and distance to Route B"


def test_single_route() -> None:
    result = recommend([route("A")])
    assert result.route_id == "A"
    assert result.criterion == Criterion.ONLY_ROUTE
    assert result.runner_up_id is None


@pytest.mark.parametrize(
    ("routes", "message"),
    [([], "at least one"), ([route("A"), route("A")], "unique")],
)
def test_recommend_rejects_invalid_input(routes: list[RouteMetrics], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        recommend(routes)


# --- reasons and verdicts --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("better", "worse", "reason"),
    [
        (
            route("A"),
            route("B", severe=42.5, low=57.5),
            "Fewer Severe miles: 0.0 vs 42.5 on Route B",
        ),
        (
            route("A"),
            route("B", no_travel=3, low=97),
            "Fewer No Travel miles: 0.0 vs 3.0 on Route B",
        ),
        (route("A"), route("B", high=7, low=93), "Fewer High miles: 0.0 vs 7.0 on Route B"),
        (
            route("A"),
            route("B", moderate=50, low=50),
            "Lower average risk: 0.00 vs 0.50 on Route B",
        ),
        (
            route("A", hours=17 + 20 / 60),
            route("B", hours=18 + 5 / 60),
            "Same weather risk, faster: 17 h 20 min vs 18 h 05 min on Route B",
        ),
        (
            route("A", low=99),
            route("B"),
            "Same risk and time, shorter: 99.0 mi vs 100.0 mi on Route B",
        ),
    ],
)
def test_reason_text(better: RouteMetrics, worse: RouteMetrics, reason: str) -> None:
    assert recommend([worse, better]).reason == reason


@pytest.mark.parametrize(
    ("metrics", "verdict"),
    [
        (route("A"), Verdict.CLEAR),
        (route("A", moderate=50, low=50), Verdict.CLEAR),
        (route("A", high=1, low=99), Verdict.CAUTION),
        (route("A", severe=1, high=5, low=94), Verdict.SEVERE),
        (route("A", no_travel=1, low=99), Verdict.NO_SAFE_ROUTE),
    ],
)
def test_verdicts(metrics: RouteMetrics, verdict: Verdict) -> None:
    assert recommend([metrics]).verdict == verdict


def test_no_safe_route_when_every_route_has_no_travel() -> None:
    result = recommend([route("A", no_travel=5, low=95), route("B", no_travel=2, low=98)])
    assert result.route_id == "B"
    assert result.verdict == Verdict.NO_SAFE_ROUTE


@pytest.mark.parametrize(
    ("seconds", "text"),
    [(0, "0 min"), (59 * 60, "59 min"), (3600, "1 h 00 min"), (62_430, "17 h 21 min")],
)
def test_format_duration(seconds: int, text: str) -> None:
    assert format_duration(seconds) == text
