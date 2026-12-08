"""Reading an hourly forecast at an arbitrary time. Design doc §6.4.

* Wind and gusts are instantaneous: linear interpolation between the surrounding hours.
* Rain, showers and snowfall are totals for the *preceding* hour, so the value stamped at
  ``ceil(t)`` is the rate for the hour containing ``t``.
* Temperature and weather code use the nearest hour.
* Forecast points are snapped to a 0.05° cell (~5 km, the forecast models' resolution) so
  nearby checkpoints share one forecast.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from modules.risk.rules import round_half_up, round_precip, round_wind
from modules.shared.geo import LatLon

HOUR_S = 3600
CELL_DEG = 0.05


class ForecastUnavailableError(Exception):
    """The forecast does not cover the requested time, or has missing values there."""


@dataclass(frozen=True, slots=True)
class HourlySeries:
    """Hourly forecast for one location. Index ``i`` is the hour ``start_unix + i * 3600``."""

    start_unix: int
    wind_mph: Sequence[float | None]
    gust_mph: Sequence[float | None]
    rain_in: Sequence[float | None]  # rain + showers over the preceding hour
    snow_in: Sequence[float | None]  # snowfall over the preceding hour
    temp_f: Sequence[float | None]
    weather_code: Sequence[int | None]

    def __post_init__(self) -> None:
        if self.start_unix % HOUR_S:
            raise ValueError("start_unix must be on the hour")
        n = len(self.wind_mph)
        columns = (self.gust_mph, self.rain_in, self.snow_in, self.temp_f, self.weather_code)
        if n == 0 or any(len(col) != n for col in columns):
            raise ValueError("all hourly columns must be non-empty and the same length")

    @property
    def hours(self) -> int:
        return len(self.wind_mph)

    @property
    def end_unix(self) -> int:
        return self.start_unix + (self.hours - 1) * HOUR_S

    def covers(self, t_unix: float) -> bool:
        return self.start_unix <= t_unix <= self.end_unix


@dataclass(frozen=True, slots=True)
class WeatherSample:
    """Weather at one place and time, rounded to the precision shown in the UI."""

    wind_mph: float
    gust_mph: float
    rain_in_hr: float
    snow_in_hr: float
    temp_f: float
    weather_code: int


def _value(column: Sequence[float | None], i: int, name: str) -> float:
    value = column[i]
    if value is None or not math.isfinite(value):
        raise ForecastUnavailableError(f"missing {name} at hour index {i}")
    return float(value)


def _code(column: Sequence[int | None], i: int) -> int:
    value = column[i]
    if value is None:
        raise ForecastUnavailableError(f"missing weather_code at hour index {i}")
    return int(value)


def sample_at(series: HourlySeries, t_unix: float) -> WeatherSample:
    if not series.covers(t_unix):
        raise ForecastUnavailableError(
            f"time {t_unix:.0f} is outside the forecast ({series.start_unix}–{series.end_unix})"
        )
    position = (t_unix - series.start_unix) / HOUR_S
    lo = math.floor(position)
    hi = min(lo + 1, series.hours - 1)
    frac = position - lo
    bucket = math.ceil(position)  # hour whose accumulation contains t
    nearest = min(int(position + 0.5), series.hours - 1)

    def lerp(column: Sequence[float | None], name: str) -> float:
        a = _value(column, lo, name)
        if frac == 0:
            return a
        return a + (_value(column, hi, name) - a) * frac

    return WeatherSample(
        wind_mph=round_wind(max(0.0, lerp(series.wind_mph, "wind"))),
        gust_mph=round_wind(max(0.0, lerp(series.gust_mph, "gust"))),
        rain_in_hr=round_precip(max(0.0, _value(series.rain_in, bucket, "rain"))),
        snow_in_hr=round_precip(max(0.0, _value(series.snow_in, bucket, "snow"))),
        temp_f=round_half_up(_value(series.temp_f, nearest, "temperature"), 1),
        weather_code=_code(series.weather_code, nearest),
    )


def snap_to_cell(point: LatLon, cell_deg: float = CELL_DEG) -> LatLon:
    """Centre of the forecast cell containing ``point`` (shared cache/dedup key)."""
    return LatLon(
        round_half_up(round(point.lat / cell_deg) * cell_deg, 4),
        round_half_up(round(point.lon / cell_deg) * cell_deg, 4),
    )
