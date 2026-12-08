"""Truck driving time and Hours-of-Service (HOS) elapsed time. Design doc §6.1 and §6.3.

Simplified Hours-of-Service model (driver starts fresh). The defaults are the US FMCSA
property-carrier rules; ``modules.trips.regions`` picks the rules for each trip (EU: 9 h, a
45 min break after 4.5 h, 11 h rest).

US rules:

* at most 11 h of driving per shift, then 10 h off duty;
* a 30-minute break once 8 h of cumulative driving have passed in the shift.

The 14-hour window cannot bind (the only on-duty time is driving + breaks = 11.5 h) and the
70-hour/8-day cycle cannot bind for trips capped at 3,500 mi (~58 h of driving).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

HOUR = 3600.0


@dataclass(frozen=True, slots=True)
class HosPolicy:
    enabled: bool = True
    max_driving_s: float = 11 * HOUR
    break_after_s: float = 8 * HOUR
    break_s: float = 0.5 * HOUR
    rest_s: float = 10 * HOUR

    @property
    def shift_elapsed_s(self) -> float:
        """Wall-clock length of one full shift plus its rest."""
        return self.max_driving_s + self.break_s + self.rest_s


NO_HOS = HosPolicy(enabled=False)


class StopType(StrEnum):
    BREAK = "break"
    REST = "rest"


@dataclass(frozen=True, slots=True)
class HosStop:
    type: StopType
    drive_s: float  # cumulative driving time at which the stop begins
    start_s: float  # elapsed seconds since departure
    end_s: float


def elapsed_seconds(drive_s: float, policy: HosPolicy = HosPolicy()) -> float:
    """Wall-clock seconds since departure when cumulative driving time is ``drive_s``.

    Arriving exactly at a limit (8 h or 11 h of driving) happens *before* the stop.
    """
    if drive_s < 0:
        raise ValueError("drive_s must be non-negative")
    if not policy.enabled or drive_s == 0:
        return drive_s
    completed_shifts = math.ceil(drive_s / policy.max_driving_s) - 1
    in_shift = drive_s - completed_shifts * policy.max_driving_s  # in (0, max_driving_s]
    took_break = in_shift > policy.break_after_s
    return (
        completed_shifts * policy.shift_elapsed_s + in_shift + (policy.break_s if took_break else 0)
    )


def hos_stops(total_drive_s: float, policy: HosPolicy = HosPolicy()) -> list[HosStop]:
    """Every break and rest needed before the destination is reached."""
    if not policy.enabled:
        return []
    stops: list[HosStop] = []
    shift_start = 0.0
    while True:
        break_at = shift_start + policy.break_after_s
        if break_at >= total_drive_s:
            break
        start = elapsed_seconds(break_at, policy)
        stops.append(HosStop(StopType.BREAK, break_at, start, start + policy.break_s))

        rest_at = shift_start + policy.max_driving_s
        if rest_at >= total_drive_s:
            break
        start = elapsed_seconds(rest_at, policy)
        stops.append(HosStop(StopType.REST, rest_at, start, start + policy.rest_s))
        shift_start = rest_at
    return stops


def cap_segment_seconds(
    segment_miles: Sequence[float], segment_seconds: Sequence[float], max_mph: float
) -> list[float]:
    """Slow any segment faster than ``max_mph`` down to it (trucks are governed, §6.1)."""
    if len(segment_miles) != len(segment_seconds):
        raise ValueError("segment arrays must have the same length")
    if max_mph <= 0:
        raise ValueError("max_mph must be positive")
    return [
        max(seconds, miles / max_mph * HOUR)
        for miles, seconds in zip(segment_miles, segment_seconds, strict=True)
    ]


def cumulative(values: Sequence[float]) -> list[float]:
    """Running total starting at 0 (one longer than ``values``)."""
    totals = [0.0]
    for value in values:
        totals.append(totals[-1] + value)
    return totals
