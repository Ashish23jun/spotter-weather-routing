from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from modules.shared.geo import LatLon


@dataclass(frozen=True, slots=True)
class Place:
    label: str  # e.g. "Springfield, IL" or "1600 Pennsylvania Ave NW, Washington, DC"
    lat: float
    lon: float

    @property
    def point(self) -> LatLon:
        return LatLon(self.lat, self.lon)


class Geocoder(Protocol):
    name: str

    def search(self, query: str, limit: int) -> list[Place]:
        """Places in the contiguous US matching ``query``, best first."""
        ...
