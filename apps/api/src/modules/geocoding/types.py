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


@dataclass(frozen=True, slots=True)
class SearchResult:
    places: list[Place]
    # Only cities and towns were searched: every street-capable geocoder failed.
    limited: bool = False


class Geocoder(Protocol):
    name: str
    # Streets and addresses ("MG Road"), not only cities and towns. When every geocoder that
    # can find them fails, the search says so instead of a bare "no matches".
    finds_addresses: bool

    def search(self, query: str, limit: int, near: LatLon | None = None) -> list[Place]:
        """Places anywhere in the world matching ``query``, best first; ``near`` ranks nearby
        places higher without hiding well-known ones far away."""
        ...


class ReverseGeocoder(Protocol):
    name: str

    def reverse(self, point: LatLon) -> Place | None:
        """The nearest named place to ``point``, or ``None`` if there is none."""
        ...
