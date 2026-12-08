"""Route metrics and recommendation. Implements design doc §6.5.

Routes are ranked by, in order (smaller is better):

0. No Travel miles   (added rule, D-6: a No Travel route must never beat a Severe one)
1. Severe miles
2. High miles
3. Distance-weighted average risk
4. Total travel time including HOS stops
5. Distance, then route id (deterministic tie-break)

Miles are compared at 0.1 mi and average risk at 0.01, i.e. at the precision shown in the UI
(D-7), so a difference the driver cannot see never outweighs travel time.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from modules.risk.rules import RiskLevel, round_half_up

MILES_DECIMALS = 1
AVG_RISK_DECIMALS = 2


class Verdict(StrEnum):
    CLEAR = "CLEAR"
    CAUTION = "CAUTION"
    SEVERE = "SEVERE"
    NO_SAFE_ROUTE = "NO_SAFE_ROUTE"


class Criterion(StrEnum):
    NO_TRAVEL_MILES = "no_travel_mi"
    SEVERE_MILES = "severe_mi"
    HIGH_MILES = "high_mi"
    AVG_RISK = "avg_risk"
    TOTAL_TIME = "total_seconds"
    DISTANCE = "distance_mi"
    ONLY_ROUTE = "only_route"
    IDENTICAL = "identical"


@dataclass(frozen=True, slots=True)
class CoveredLevel:
    """A checkpoint's risk level and the miles of route it represents (design doc §6.2)."""

    level: RiskLevel
    miles: float


@dataclass(frozen=True, slots=True)
class RouteMetrics:
    route_id: str
    distance_mi: float
    total_seconds: int
    miles_by_level: dict[RiskLevel, float]  # rounded to 0.1 mi
    avg_risk: float  # 0–4, rounded to 0.01
    max_level: RiskLevel

    def miles(self, level: RiskLevel) -> float:
        return self.miles_by_level[level]


@dataclass(frozen=True, slots=True)
class Recommendation:
    route_id: str
    verdict: Verdict
    ranking: tuple[str, ...]  # route ids, best first
    criterion: Criterion  # first criterion that separated the winner from the runner-up
    runner_up_id: str | None
    winner_value: float | None
    runner_up_value: float | None
    reason: str


def compute_metrics(
    route_id: str, distance_mi: float, total_seconds: int, covered: Sequence[CoveredLevel]
) -> RouteMetrics:
    """Aggregate checkpoint levels into per-route metrics (distance-weighted)."""
    if distance_mi <= 0:
        raise ValueError("distance_mi must be positive")
    if not covered:
        raise ValueError("a route needs at least one checkpoint")
    totals = dict.fromkeys(RiskLevel, 0.0)
    weighted = 0.0
    for item in covered:
        totals[item.level] += item.miles
        weighted += int(item.level) * item.miles
    return RouteMetrics(
        route_id=route_id,
        distance_mi=round_half_up(distance_mi, MILES_DECIMALS),
        total_seconds=total_seconds,
        miles_by_level={lvl: round_half_up(mi, MILES_DECIMALS) for lvl, mi in totals.items()},
        avg_risk=round_half_up(weighted / distance_mi, AVG_RISK_DECIMALS),
        max_level=max(item.level for item in covered),
    )


_ORDERED_CRITERIA = (
    Criterion.NO_TRAVEL_MILES,
    Criterion.SEVERE_MILES,
    Criterion.HIGH_MILES,
    Criterion.AVG_RISK,
    Criterion.TOTAL_TIME,
    Criterion.DISTANCE,
)


def _criterion_value(m: RouteMetrics, criterion: Criterion) -> float:
    match criterion:
        case Criterion.NO_TRAVEL_MILES:
            return m.miles(RiskLevel.NO_TRAVEL)
        case Criterion.SEVERE_MILES:
            return m.miles(RiskLevel.SEVERE)
        case Criterion.HIGH_MILES:
            return m.miles(RiskLevel.HIGH)
        case Criterion.AVG_RISK:
            return m.avg_risk
        case Criterion.TOTAL_TIME:
            return float(m.total_seconds)
        case Criterion.DISTANCE:
            return m.distance_mi
    raise ValueError(f"not a ranking criterion: {criterion}")  # pragma: no cover


def ranking_key(m: RouteMetrics) -> tuple[float | str, ...]:
    return (*(_criterion_value(m, c) for c in _ORDERED_CRITERIA), m.route_id)


def verdict_for(m: RouteMetrics) -> Verdict:
    if m.miles(RiskLevel.NO_TRAVEL) > 0:
        return Verdict.NO_SAFE_ROUTE
    if m.miles(RiskLevel.SEVERE) > 0:
        return Verdict.SEVERE
    if m.miles(RiskLevel.HIGH) > 0:
        return Verdict.CAUTION
    return Verdict.CLEAR


def format_duration(seconds: float) -> str:
    total_minutes = int(round_half_up(seconds / 60, 0))
    hours, minutes = divmod(total_minutes, 60)
    return f"{hours} h {minutes:02d} min" if hours else f"{minutes} min"


def _reason(criterion: Criterion, winner: float, runner: float, runner_id: str) -> str:
    vs = f"on Route {runner_id}"
    match criterion:
        case Criterion.NO_TRAVEL_MILES:
            return f"Fewer No Travel miles: {winner:.1f} vs {runner:.1f} {vs}"
        case Criterion.SEVERE_MILES:
            return f"Fewer Severe miles: {winner:.1f} vs {runner:.1f} {vs}"
        case Criterion.HIGH_MILES:
            return f"Fewer High miles: {winner:.1f} vs {runner:.1f} {vs}"
        case Criterion.AVG_RISK:
            return f"Lower average risk: {winner:.2f} vs {runner:.2f} {vs}"
        case Criterion.TOTAL_TIME:
            return (
                f"Same weather risk, faster: {format_duration(winner)} "
                f"vs {format_duration(runner)} {vs}"
            )
        case Criterion.DISTANCE:
            return f"Same risk and time, shorter: {winner:.1f} mi vs {runner:.1f} mi {vs}"
    raise ValueError(f"no reason text for {criterion}")  # pragma: no cover


def recommend(metrics: Sequence[RouteMetrics]) -> Recommendation:
    """Rank routes and explain the choice (design doc §6.5)."""
    if not metrics:
        raise ValueError("need at least one route")
    if len({m.route_id for m in metrics}) != len(metrics):
        raise ValueError("route ids must be unique")

    ranked = sorted(metrics, key=ranking_key)
    winner = ranked[0]
    ranking = tuple(m.route_id for m in ranked)
    verdict = verdict_for(winner)

    if len(ranked) == 1:
        return Recommendation(
            winner.route_id, verdict, ranking, Criterion.ONLY_ROUTE, None, None, None,
            "Only route available",
        )  # fmt: skip

    runner = ranked[1]
    for criterion in _ORDERED_CRITERIA:
        w, r = _criterion_value(winner, criterion), _criterion_value(runner, criterion)
        if w != r:
            return Recommendation(
                winner.route_id, verdict, ranking, criterion, runner.route_id, w, r,
                _reason(criterion, w, r, runner.route_id),
            )  # fmt: skip

    return Recommendation(
        winner.route_id, verdict, ranking, Criterion.IDENTICAL, runner.route_id, None, None,
        f"Identical risk, time and distance to Route {runner.route_id}",
    )  # fmt: skip
