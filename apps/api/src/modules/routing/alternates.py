"""Choosing three genuinely different routes. Design doc §6.6 (pure functions)."""

from __future__ import annotations

from collections.abc import Sequence

from modules.routing.types import RawRoute
from modules.shared.geo import (
    LatLon,
    bearing_deg,
    cumulative_miles,
    destination,
    haversine_mi,
    point_at,
)

MAX_OVERLAP = 0.85
MAX_TIME_RATIO = 1.5
OVERLAP_SAMPLE_MI = 1.0
OVERLAP_NEAR_MI = 0.3
_HASH_SPACING_MI = 0.25
_CELL_DEG = 0.01  # spatial-hash cell, ~0.7 mi: neighbours cover the 0.3 mi radius
VIA_OFFSETS = (0.15, -0.15, 0.25, -0.25)  # fraction of the straight-line trip length


def resample(points: Sequence[LatLon], spacing_mi: float) -> list[LatLon]:
    cum = cumulative_miles(points)
    total = cum[-1] if cum else 0.0
    if total == 0:
        return list(points[:1])
    count = max(1, int(total / spacing_mi))
    return [point_at(points, cum, total * k / count) for k in range(count + 1)]


def _cell(p: LatLon) -> tuple[int, int]:
    return int(p.lat // _CELL_DEG), int(p.lon // _CELL_DEG)


def _coverage(a: Sequence[LatLon], b: Sequence[LatLon]) -> float:
    """Share of 1-mile samples on ``a`` lying within 0.3 mi of ``b``."""
    buckets: dict[tuple[int, int], list[LatLon]] = {}
    for p in resample(b, _HASH_SPACING_MI):
        buckets.setdefault(_cell(p), []).append(p)
    samples = resample(a, OVERLAP_SAMPLE_MI)
    near = 0
    for s in samples:
        ci, cj = _cell(s)
        if any(
            haversine_mi(s, q) <= OVERLAP_NEAR_MI
            for di in (-1, 0, 1)
            for dj in (-1, 0, 1)
            for q in buckets.get((ci + di, cj + dj), ())
        ):
            near += 1
    return near / len(samples)


def overlap(a: Sequence[LatLon], b: Sequence[LatLon]) -> float:
    """Symmetric overlap: the larger of a→b and b→a coverage (0 = disjoint, 1 = identical)."""
    return max(_coverage(a, b), _coverage(b, a))


def via_candidates(origin: LatLon, dest: LatLon, primary: Sequence[LatLon]) -> list[LatLon]:
    """Waypoints pushed sideways from the primary route's midpoint, nearest offsets first."""
    straight = haversine_mi(origin, dest)
    cum = cumulative_miles(primary)
    middle = point_at(primary, cum, cum[-1] / 2)
    heading = bearing_deg(origin, dest)
    return [
        destination(middle, (heading + (90 if offset > 0 else -90)) % 360, abs(offset) * straight)
        for offset in VIA_OFFSETS
    ]


def is_distinct(
    candidate: RawRoute,
    kept: Sequence[RawRoute],
    *,
    max_overlap: float = MAX_OVERLAP,
    max_time_ratio: float = MAX_TIME_RATIO,
) -> bool:
    """A candidate is acceptable if it is not too slow and differs enough from every kept route."""
    if kept:
        fastest = min(r.drive_seconds for r in [*kept, candidate])
        if candidate.drive_seconds > max_time_ratio * fastest:
            return False
    return all(overlap(candidate.points, r.points) < max_overlap for r in kept)


def select_distinct(
    candidates: Sequence[RawRoute],
    limit: int = 3,
    *,
    max_overlap: float = MAX_OVERLAP,
    max_time_ratio: float = MAX_TIME_RATIO,
) -> list[RawRoute]:
    """Keep candidates in order while they are distinct, up to ``limit``.

    The first candidate is always taken. A kept route that becomes too slow relative to a later,
    faster route is dropped, so every result is within ``max_time_ratio`` of the fastest (the
    fastest itself is always kept, so the result is never empty for non-empty input).
    """
    kept: list[RawRoute] = []
    for candidate in candidates:
        if len(kept) == limit:
            break
        if not kept or is_distinct(
            candidate, kept, max_overlap=max_overlap, max_time_ratio=max_time_ratio
        ):
            kept.append(candidate)
    fastest = min((r.drive_seconds for r in kept), default=0.0)
    return [r for r in kept if r.drive_seconds <= max_time_ratio * fastest]
