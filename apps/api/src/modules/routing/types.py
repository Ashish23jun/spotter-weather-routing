from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from modules.shared.geo import LatLon


@dataclass(frozen=True, slots=True)
class RawRoute:
    """A provider route: polyline plus the provider's driving time for every segment."""

    points: tuple[LatLon, ...]
    segment_seconds: tuple[float, ...]  # len(points) - 1
    via: str  # main roads, e.g. "I 80 / US 36"; may be empty
    provider: str

    def __post_init__(self) -> None:
        if len(self.points) < 2:
            raise ValueError("a route needs at least two points")
        if len(self.segment_seconds) != len(self.points) - 1:
            raise ValueError("need one duration per segment")

    @property
    def drive_seconds(self) -> float:
        return sum(self.segment_seconds)


class NoRouteError(Exception):
    """The provider found no drivable route between the locations."""


class DistanceLimitError(Exception):
    """The provider refuses trips this long (the public Valhalla server caps at 1,500 km)."""


class RoutingProvider(Protocol):
    name: str
    truck_aware: bool  # honours vehicle weight

    def routes(
        self,
        origin: LatLon,
        destination: LatLon,
        *,
        gross_weight_lb: float,
        via: LatLon | None = None,
        alternates: int = 0,
    ) -> list[RawRoute]:
        """Best route first. ``alternates`` extra routes are requested when ``via`` is None."""
        ...
