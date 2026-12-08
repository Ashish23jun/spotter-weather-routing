from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from modules.shared.geo import LatLon


@dataclass(frozen=True, slots=True)
class Place:
    label: str  # e.g. "Springfield, IL" or "Pune, Maharashtra, India"
    lat: float
    lon: float

    @property
    def point(self) -> LatLon:
        return LatLon(self.lat, self.lon)


class Geocoder(Protocol):
    name: str

    def search(self, query: str, limit: int, near: LatLon | None = None) -> list[Place]:
        """Places anywhere in the world matching ``query``, best first; ``near`` ranks nearby
        places higher without hiding well-known ones far away."""
        ...


class ReverseGeocoder(Protocol):
    name: str

    def reverse(self, point: LatLon) -> Place | None:
        """The nearest named place to ``point``, or ``None`` if there is none."""
        ...
