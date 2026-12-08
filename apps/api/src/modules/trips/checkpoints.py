"""Checkpoint sampling along a route. Design doc §6.2.

Checkpoints sit at mile 0, N, 2N, … and at the destination. Each one "covers" the route from
halfway back to its previous checkpoint to halfway forward to its next one, so the covered
miles of all checkpoints add up to exactly the route length.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from modules.shared.geo import LatLon, point_at, value_at

ALLOWED_INTERVALS_MI = (10, 25, 50)
DESTINATION_MERGE_MI = 0.1


@dataclass(frozen=True, slots=True)
class RouteTrack:
    """A route polyline with per-vertex cumulative miles and driving seconds."""

    points: Sequence[LatLon]
    miles: Sequence[float]
    drive_s: Sequence[float]

    def __post_init__(self) -> None:
        if not (len(self.points) == len(self.miles) == len(self.drive_s)):
            raise ValueError("points, miles and drive_s must have the same length")
        if len(self.points) < 2:
            raise ValueError("a route needs at least two points")
        if self.miles[-1] <= 0:
            raise ValueError("route has zero length")
        if any(b < a for a, b in zip(self.miles, self.miles[1:], strict=False)) or any(
            b < a for a, b in zip(self.drive_s, self.drive_s[1:], strict=False)
        ):
            raise ValueError("miles and drive_s must be non-decreasing")

    @property
    def length_mi(self) -> float:
        return self.miles[-1]

    @property
    def total_drive_s(self) -> float:
        return self.drive_s[-1]

    def position_at_mile(self, mile: float) -> LatLon:
        return point_at(self.points, self.miles, mile)

    def drive_s_at_mile(self, mile: float) -> float:
        return value_at(self.drive_s, self.miles, mile)

    def mile_at_drive_s(self, seconds: float) -> float:
        """Inverse lookup, used to place HOS stops on the map."""
        return value_at(self.miles, self.drive_s, seconds)


@dataclass(frozen=True, slots=True)
class Checkpoint:
    seq: int
    mile: float
    position: LatLon
    drive_s: float
    coverage_start_mi: float
    coverage_end_mi: float

    @property
    def coverage_mi(self) -> float:
        return self.coverage_end_mi - self.coverage_start_mi


def checkpoint_miles(length_mi: float, interval_mi: float) -> list[float]:
    """Mile marks: 0, N, 2N, … below the length, then the destination."""
    if interval_mi <= 0:
        raise ValueError("interval_mi must be positive")
    if length_mi <= 0:
        raise ValueError("length_mi must be positive")
    marks: list[float] = []
    k = 0
    while k * interval_mi < length_mi:
        marks.append(k * interval_mi)
        k += 1
    if len(marks) > 1 and length_mi - marks[-1] <= DESTINATION_MERGE_MI:
        marks.pop()  # destination replaces a mark that is practically on top of it
    marks.append(length_mi)
    return marks


def sample_checkpoints(track: RouteTrack, interval_mi: float) -> list[Checkpoint]:
    marks = checkpoint_miles(track.length_mi, interval_mi)
    checkpoints: list[Checkpoint] = []
    for seq, mile in enumerate(marks):
        start = 0.0 if seq == 0 else (marks[seq - 1] + mile) / 2
        end = track.length_mi if seq == len(marks) - 1 else (mile + marks[seq + 1]) / 2
        checkpoints.append(
            Checkpoint(
                seq=seq,
                mile=mile,
                position=track.position_at_mile(mile),
                drive_s=track.drive_s_at_mile(mile),
                coverage_start_mi=start,
                coverage_end_mi=end,
            )
        )
    return checkpoints
