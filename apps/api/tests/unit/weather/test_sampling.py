"""Tests for reading the forecast at an ETA (design doc §6.4)."""

from typing import Any

import pytest

from modules.shared.geo import LatLon
from modules.weather.sampling import (
    ForecastUnavailableError,
    HourlySeries,
    sample_at,
    snap_to_cell,
)

T0 = 1_765_288_800  # 2025-12-09 14:00 UTC, on the hour
HOUR = 3600


def series(**overrides: Any) -> HourlySeries:
    columns: dict[str, Any] = {
        "wind_mph": [10.0, 20.0, 30.0],
        "gust_mph": [15.0, 25.0, 45.0],
        "rain_in": [0.00, 0.12, 0.40],  # value at hour i = total for hour (i-1, i]
        "snow_in": [0.0, 0.0, 0.6],
        "temp_f": [30.0, 32.0, 34.0],
        "weather_code": [0, 61, 63],
    }
    columns |= overrides
    return HourlySeries(start_unix=T0, **columns)


def test_exactly_on_the_hour_uses_that_hour() -> None:
    s = sample_at(series(), T0 + HOUR)
    assert (s.wind_mph, s.rain_in_hr, s.temp_f, s.weather_code) == (20.0, 0.12, 32.0, 61)


def test_wind_is_interpolated_linearly() -> None:
    s = sample_at(series(), T0 + 1.25 * HOUR)
    assert s.wind_mph == 22.5
    assert s.gust_mph == 30.0


def test_precipitation_uses_the_hour_that_contains_t() -> None:
    # 14:30 lies in the hour (14:00, 15:00], whose total is stamped at 15:00 (index 1).
    assert sample_at(series(), T0 + 0.5 * HOUR).rain_in_hr == 0.12
    # 15:01 lies in (15:00, 16:00] → index 2.
    assert sample_at(series(), T0 + HOUR + 60).rain_in_hr == 0.40
    assert sample_at(series(), T0 + HOUR + 60).snow_in_hr == 0.6


def test_temperature_and_code_use_nearest_hour() -> None:
    assert sample_at(series(), T0 + 0.49 * HOUR).temp_f == 30.0
    assert sample_at(series(), T0 + 0.5 * HOUR).weather_code == 61  # half rounds up


def test_values_are_rounded_to_display_precision() -> None:
    s = sample_at(series(wind_mph=[10.04, 10.04, 10.04], rain_in=[0.0, 0.125, 0.0]), T0 + HOUR)
    assert s.wind_mph == 10.0
    assert s.rain_in_hr == 0.13


def test_end_of_series_is_covered() -> None:
    s = sample_at(series(), T0 + 2 * HOUR)
    assert s.wind_mph == 30.0


@pytest.mark.parametrize("offset", [-1, 2 * HOUR + 1])
def test_outside_forecast_raises(offset: int) -> None:
    with pytest.raises(ForecastUnavailableError, match="outside"):
        sample_at(series(), T0 + offset)


def test_missing_value_raises_rather_than_guessing() -> None:
    with pytest.raises(ForecastUnavailableError, match="missing wind"):
        sample_at(series(wind_mph=[10.0, None, 30.0]), T0 + 1.5 * HOUR)
    with pytest.raises(ForecastUnavailableError, match="missing weather_code"):
        sample_at(series(weather_code=[0, None, 1]), T0 + HOUR)


def test_negative_model_noise_is_clamped_to_zero() -> None:
    assert sample_at(series(rain_in=[0.0, -0.001, 0.0]), T0 + HOUR).rain_in_hr == 0.0


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"start_unix": T0 + 1}, "on the hour"),
        ({"gust_mph": [1.0]}, "same length"),
    ],
)
def test_series_validation(kwargs: dict[str, Any], message: str) -> None:
    base = {
        "start_unix": T0,
        "wind_mph": [1.0, 2.0],
        "gust_mph": [1.0, 2.0],
        "rain_in": [0.0, 0.0],
        "snow_in": [0.0, 0.0],
        "temp_f": [1.0, 2.0],
        "weather_code": [0, 0],
    } | kwargs
    with pytest.raises(ValueError, match=message):
        HourlySeries(**base)


def test_snap_to_cell() -> None:
    assert snap_to_cell(LatLon(41.8781, -87.6298)) == LatLon(41.9, -87.65)
    assert snap_to_cell(LatLon(41.874, -87.624)) == LatLon(41.85, -87.6)
    # Two checkpoints ~1 mi apart share a forecast cell.
    assert snap_to_cell(LatLon(39.7392, -104.9903)) == snap_to_cell(LatLon(39.745, -104.98))
