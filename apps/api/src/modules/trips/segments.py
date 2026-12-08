"""Splitting a route polyline into risk-coloured pieces for the map (design doc FR-7)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from modules.risk.rules import RiskLevel
from modules.shared.geo import LatLon, point_at


@dataclass(frozen=True, slots=True)
class RiskSegment:
    level: RiskLevel
    points: tuple[LatLon, ...]


def slice_polyline(
    points: Sequence[LatLon], cumulative: Sequence[float], start_mi: float, end_mi: float
) -> list[LatLon]:
    """The polyline between two mile marks, with interpolated end points."""
    if end_mi < start_mi:
        raise ValueError("end_mi must not be before start_mi")
    inner = [p for p, m in zip(points, cumulative, strict=True) if start_mi < m < end_mi]
    return [point_at(points, cumulative, start_mi), *inner, point_at(points, cumulative, end_mi)]


def risk_segments(
    points: Sequence[LatLon],
    cumulative: Sequence[float],
    ranges: Sequence[tuple[float, float, RiskLevel]],
) -> list[RiskSegment]:
    """One segment per run of equal risk; consecutive ranges with the same level are merged."""
    merged: list[tuple[float, float, RiskLevel]] = []
    for start, end, level in ranges:
        if merged and merged[-1][2] == level and abs(merged[-1][1] - start) < 1e-9:
            merged[-1] = (merged[-1][0], end, level)
        else:
            merged.append((start, end, level))
    return [
        RiskSegment(level, tuple(slice_polyline(points, cumulative, start, end)))
        for start, end, level in merged
    ]
