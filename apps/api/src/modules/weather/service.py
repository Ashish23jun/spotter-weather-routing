"""Forecasts for many points: cell dedup, 6-hour-aligned cache windows, batching (§6.4, §7.3)."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Protocol

from core import cache
from core.exceptions import ApiError
from modules.shared.geo import LatLon
from modules.weather.providers.open_meteo import MAX_LOCATIONS_PER_REQUEST, ForecastRangeError
from modules.weather.sampling import HourlySeries, snap_to_cell

HOUR_S = 3600
WINDOW_ALIGN_S = 6 * HOUR_S
CACHE_TTL_S = 30 * 60
FORECAST_DAYS = 16  # Open-Meteo: today + 15 days
FETCH_WORKERS = 4


class ForecastProvider(Protocol):
    name: str

    def fetch(
        self, points: Sequence[LatLon], start_unix: int, end_unix: int
    ) -> list[HourlySeries]: ...


def horizon_end_unix(now: datetime) -> int:
    """Last forecast hour offered: 23:00 UTC on the 15th day after today."""
    midnight = now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    return int((midnight + timedelta(days=FORECAST_DAYS) - timedelta(hours=1)).timestamp())


def outside_horizon(message: str = "") -> ApiError:
    return ApiError(
        "OUTSIDE_FORECAST_HORIZON",
        message
        or "This trip ends after the weather forecast does (about 15 days ahead). "
        "Choose an earlier departure.",
    )


class WeatherService:
    def __init__(
        self,
        provider: ForecastProvider,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.provider = provider
        self._clock = clock

    def window(self, start_unix: float, end_unix: float) -> tuple[int, int]:
        """Cache-friendly window: widened to 6-hour boundaries, clipped to the forecast."""
        horizon = horizon_end_unix(self._clock())
        if end_unix > horizon:
            raise outside_horizon()
        start = int(start_unix // WINDOW_ALIGN_S * WINDOW_ALIGN_S)
        end = int(math.ceil(end_unix / WINDOW_ALIGN_S) * WINDOW_ALIGN_S)
        return start, min(end, horizon)

    def series_for(
        self, points: Iterable[LatLon], start_unix: float, end_unix: float
    ) -> dict[LatLon, HourlySeries]:
        """Forecast for the 0.05° cell of each point, covering ``start..end``.

        Keys are cell centres (:func:`snap_to_cell`); look points up with the same function.
        """
        start, end = self.window(start_unix, end_unix)
        cells = sorted({snap_to_cell(p) for p in points}, key=lambda c: (c.lat, c.lon))
        keys = {c: cache.make_key("forecast", c.lat, c.lon, start, end) for c in cells}
        found = cache.get_many(list(keys.values()))
        result = {c: found[k] for c, k in keys.items() if k in found}
        missing = [c for c in cells if c not in result]

        chunks = [
            missing[i : i + MAX_LOCATIONS_PER_REQUEST]
            for i in range(0, len(missing), MAX_LOCATIONS_PER_REQUEST)
        ]
        try:
            with ThreadPoolExecutor(max_workers=FETCH_WORKERS) as pool:
                fetched = list(
                    pool.map(lambda chunk: self.provider.fetch(chunk, start, end), chunks)
                )
        except ForecastRangeError as exc:
            raise outside_horizon() from exc

        new: dict[str, HourlySeries] = {}
        for chunk, series_list in zip(chunks, fetched, strict=True):
            for cell, series in zip(chunk, series_list, strict=True):
                result[cell] = series
                new[keys[cell]] = series
        if new:
            cache.set_many(new, CACHE_TTL_S)
        return result
