"""Open-Meteo adapter and the forecast service: windows, horizon, batching, cache (§6.4, §7.3)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

import httpx
import pytest

from core.exceptions import ApiError
from core.http import UpstreamUnavailableError
from modules.shared.geo import LatLon
from modules.weather.providers.open_meteo import MAX_LOCATIONS_PER_REQUEST, OpenMeteoForecast
from modules.weather.sampling import HourlySeries, snap_to_cell
from modules.weather.service import WeatherService, horizon_end_unix
from tests.helpers import calm_series, client_for

NOW = datetime(2026, 12, 8, 14, 20, tzinfo=UTC)
T0 = int(datetime(2026, 12, 8, 12, tzinfo=UTC).timestamp())
HOUR = 3600


def _location(
    start: int, hours: int, rain: float = 0.01, showers: float = 0.02
) -> dict[str, object]:
    return {
        "hourly": {
            "time": [start + i * HOUR for i in range(hours)],
            "wind_speed_10m": [10.0] * hours,
            "wind_gusts_10m": [20.0] * hours,
            "rain": [rain] * hours,
            "showers": [showers] * hours,
            "snowfall": [0.0] * hours,
            "temperature_2m": [30.0] * hours,
            "weather_code": [61] * hours,
        }
    }


def test_adapter_parses_one_location_object_and_sums_showers() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=_location(T0, 3))  # one location → bare object

    series = OpenMeteoForecast(client_for(handler)).fetch([LatLon(40, -100)], T0, T0 + 2 * HOUR)
    assert len(series) == 1
    assert series[0].rain_in == pytest.approx([0.03, 0.03, 0.03])
    params = seen[0].url.params
    assert params["start_hour"] == "2026-12-08T12:00"
    assert params["end_hour"] == "2026-12-08T14:00"
    assert params["wind_speed_unit"] == "mph"
    assert params["precipitation_unit"] == "inch"


def test_adapter_rejects_a_misaligned_window() -> None:
    client = client_for(lambda _r: httpx.Response(200, json=_location(T0 + HOUR, 3)))
    with pytest.raises(UpstreamUnavailableError):
        OpenMeteoForecast(client).fetch([LatLon(40, -100)], T0, T0 + 2 * HOUR)


def test_adapter_rejects_a_wrong_location_count() -> None:
    client = client_for(lambda _r: httpx.Response(200, json=[_location(T0, 1)]))
    with pytest.raises(UpstreamUnavailableError):
        OpenMeteoForecast(client).fetch([LatLon(40, -100), LatLon(41, -100)], T0, T0)


def test_out_of_range_hours_become_outside_horizon() -> None:
    body = {"error": True, "reason": "Parameter 'end_hour' is out of allowed range"}
    provider = OpenMeteoForecast(client_for(lambda _r: httpx.Response(400, json=body)))
    service = WeatherService(provider, clock=lambda: NOW)
    with pytest.raises(ApiError) as info:
        service.series_for([LatLon(40, -100)], T0, T0 + HOUR)
    assert info.value.code == "OUTSIDE_FORECAST_HORIZON"


def test_horizon_is_23z_fifteen_days_after_today() -> None:
    expected = datetime(2026, 12, 23, 23, tzinfo=UTC).timestamp()
    assert horizon_end_unix(NOW) == expected


def test_window_is_aligned_to_six_hours_and_clipped_to_the_horizon() -> None:
    service = WeatherService(FakeForecast(), clock=lambda: NOW)
    assert service.window(T0 + 2.5 * HOUR, T0 + 7 * HOUR) == (T0, T0 + 12 * HOUR)
    horizon = horizon_end_unix(NOW)
    assert service.window(horizon - 2 * HOUR, horizon)[1] == horizon
    with pytest.raises(ApiError):
        service.window(T0, horizon + 1)


@dataclass
class FakeForecast:
    name: str = "fake"
    calls: list[int] = field(default_factory=list)

    def fetch(self, points: Sequence[LatLon], start_unix: int, end_unix: int) -> list[HourlySeries]:
        self.calls.append(len(points))
        hours = (end_unix - start_unix) // HOUR + 1
        return [calm_series(start_unix, hours, wind=p.lat) for p in points]


def test_series_are_keyed_by_cell_batched_and_cached() -> None:
    provider = FakeForecast()
    service = WeatherService(provider, clock=lambda: NOW)
    points = [LatLon(30 + i * 0.1, -100) for i in range(MAX_LOCATIONS_PER_REQUEST + 20)]
    near_duplicate = LatLon(points[0].lat + 0.001, -100.0)  # same 0.05° cell as points[0]
    result = service.series_for([*points, near_duplicate], T0, T0 + HOUR)
    assert sorted(provider.calls) == [20, MAX_LOCATIONS_PER_REQUEST]
    cell = snap_to_cell(points[3])
    assert result[cell].wind_mph[0] == cell.lat  # each cell got its own series
    service.series_for(points[:5], T0 + HOUR, T0 + 2 * HOUR)  # same 6-hour window
    assert len(provider.calls) == 2  # served from cache
