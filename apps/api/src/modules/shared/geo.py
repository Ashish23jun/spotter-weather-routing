"""Pure geometry helpers on WGS-84 coordinates. Distances are in statute miles.

Routes are short enough between consecutive vertices (metres to a few miles) that linear
interpolation in lat/lon is accurate to well under the sampling precision we need.
"""

from __future__ import annotations

import itertools
import math
from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass

EARTH_RADIUS_MI = 3958.7613
MILES_PER_DEG_LAT = 69.0934


@dataclass(frozen=True, slots=True)
class LatLon:
    lat: float
    lon: float

    def __reduce__(self) -> tuple[type[LatLon], tuple[float, float]]:
        # Routes are cached as tens of thousands of points; the default pickling of a frozen
        # slots dataclass rebuilds each through Python-level state handling, twice as slow.
        return (LatLon, (self.lat, self.lon))


def haversine_mi(a: LatLon, b: LatLon) -> float:
    """Great-circle distance between two points."""
    phi1, phi2 = math.radians(a.lat), math.radians(b.lat)
    d_phi = phi2 - phi1
    d_lambda = math.radians(b.lon - a.lon)
    h = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_MI * math.asin(min(1.0, math.sqrt(h)))


def miles_per_deg_lon(lat: float) -> float:
    return MILES_PER_DEG_LAT * math.cos(math.radians(lat))


def segment_miles(points: Sequence[LatLon]) -> list[float]:
    """Length of every segment of a polyline: :func:`haversine_mi`, inlined for long routes."""
    sin, cos, asin, sqrt, rad = math.sin, math.cos, math.asin, math.sqrt, math.radians
    out: list[float] = []
    if len(points) < 2:
        return out
    lon1 = points[0].lon
    phi1 = rad(points[0].lat)
    cos1 = cos(phi1)
    for p in itertools.islice(points, 1, None):
        phi2 = rad(p.lat)
        cos2 = cos(phi2)
        h = sin((phi2 - phi1) / 2) ** 2 + cos1 * cos2 * sin(rad(p.lon - lon1) / 2) ** 2
        out.append(2 * EARTH_RADIUS_MI * asin(min(1.0, sqrt(h))))
        lon1, phi1, cos1 = p.lon, phi2, cos2
    return out


def cumulative_miles(points: Sequence[LatLon]) -> list[float]:
    """Distance from the first point to every point along the polyline."""
    if not points:
        return []
    return list(itertools.accumulate(segment_miles(points), initial=0.0))


def interpolate(a: LatLon, b: LatLon, t: float) -> LatLon:
    return LatLon(a.lat + (b.lat - a.lat) * t, a.lon + (b.lon - a.lon) * t)


def locate(cumulative: Sequence[float], value: float) -> tuple[int, float]:
    """Find segment ``i`` and fraction ``t`` with ``value`` between ``cumulative[i]`` and ``[i+1]``.

    ``cumulative`` must be non-decreasing with at least two entries. Values outside the range
    are clamped to the ends. Zero-length segments are skipped (``t`` is 0 there).
    """
    if len(cumulative) < 2:
        raise ValueError("need at least two cumulative values")
    if value <= cumulative[0]:
        return 0, 0.0
    if value >= cumulative[-1]:
        return len(cumulative) - 2, 1.0
    i = bisect_right(cumulative, value) - 1
    span = cumulative[i + 1] - cumulative[i]
    return i, (value - cumulative[i]) / span if span > 0 else 0.0


def point_at(points: Sequence[LatLon], cumulative: Sequence[float], value: float) -> LatLon:
    """Position at ``value`` along a polyline whose vertices have ``cumulative`` measures."""
    i, t = locate(cumulative, value)
    return interpolate(points[i], points[i + 1], t)


def value_at(values: Sequence[float], cumulative: Sequence[float], at: float) -> float:
    """Linearly interpolate a per-vertex quantity (e.g. driving seconds) at measure ``at``."""
    i, t = locate(cumulative, at)
    return values[i] + (values[i + 1] - values[i]) * t


def bearing_deg(a: LatLon, b: LatLon) -> float:
    """Initial great-circle bearing from ``a`` to ``b``, 0–360° clockwise from north."""
    phi1, phi2 = math.radians(a.lat), math.radians(b.lat)
    d_lambda = math.radians(b.lon - a.lon)
    x = math.sin(d_lambda) * math.cos(phi2)
    y = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(d_lambda)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def destination(origin: LatLon, bearing: float, distance_mi: float) -> LatLon:
    """Point reached travelling ``distance_mi`` from ``origin`` on initial ``bearing``."""
    delta = distance_mi / EARTH_RADIUS_MI
    theta = math.radians(bearing)
    phi1, lambda1 = math.radians(origin.lat), math.radians(origin.lon)
    phi2 = math.asin(
        math.sin(phi1) * math.cos(delta) + math.cos(phi1) * math.sin(delta) * math.cos(theta)
    )
    lambda2 = lambda1 + math.atan2(
        math.sin(theta) * math.sin(delta) * math.cos(phi1),
        math.cos(delta) - math.sin(phi1) * math.sin(phi2),
    )
    return LatLon(math.degrees(phi2), (math.degrees(lambda2) + 540) % 360 - 180)


def decode_polyline(encoded: str, precision: int = 6) -> list[LatLon]:
    """Decode a Google-style encoded polyline (Valhalla uses precision 6, OSRM 5 or 6)."""
    factor = 10**precision
    points: list[LatLon] = []
    index = lat = lon = 0
    length = len(encoded)
    while index < length:
        deltas: list[int] = []
        for _ in range(2):
            shift = result = 0
            while True:
                if index >= length:
                    raise ValueError("truncated polyline")
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            deltas.append(~(result >> 1) if result & 1 else result >> 1)
        lat += deltas[0]
        lon += deltas[1]
        points.append(LatLon(lat / factor, lon / factor))
    return points


def simplify(points: Sequence[LatLon], tolerance_mi: float) -> list[int]:
    """Douglas–Peucker simplification. Returns the indices of the vertices to keep.

    Indices (not points) are returned so callers can keep parallel per-vertex arrays
    (cumulative miles, driving seconds) aligned with the simplified geometry.
    """
    n = len(points)
    if n <= 2:
        return list(range(n))
    ref_lat = math.radians(sum(p.lat for p in points) / n)
    kx = MILES_PER_DEG_LAT * math.cos(ref_lat)
    xy = [(p.lon * kx, p.lat * MILES_PER_DEG_LAT) for p in points]

    keep = [False] * n
    keep[0] = keep[-1] = True
    tolerance_sq = tolerance_mi * tolerance_mi
    stack = [(0, n - 1)]
    # The hot loop of every plan (a 1,000-mile route has ~10,000 vertices): squared distances
    # and inline clamping, no function calls per vertex.
    while stack:
        start, end = stack.pop()
        x1, y1 = xy[start]
        dx, dy = xy[end][0] - x1, xy[end][1] - y1
        seg_len_sq = dx * dx + dy * dy
        max_sq, max_i = -1.0, -1
        for i in range(start + 1, end):
            px, py = xy[i]
            px -= x1
            py -= y1
            if seg_len_sq:
                t = (px * dx + py * dy) / seg_len_sq
                if t > 1.0:
                    t = 1.0
                elif t < 0.0:
                    t = 0.0
                px -= t * dx
                py -= t * dy
            dist_sq = px * px + py * py
            if dist_sq > max_sq:
                max_sq, max_i = dist_sq, i
        if max_sq > tolerance_sq:
            keep[max_i] = True
            stack.extend(((start, max_i), (max_i, end)))
    return [i for i, kept in enumerate(keep) if kept]
