"""Open-Meteo hourly forecast. Keyless for non-commercial use; many locations per request."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from core.http import HttpClient, UpstreamRejectedError, UpstreamUnavailableError
from modules.shared.geo import LatLon
from modules.weather.sampling import HourlySeries

HOURLY_FIELDS = (
    "wind_speed_10m",
    "wind_gusts_10m",
    "rain",
    "showers",
    "snowfall",
    "temperature_2m",
    "weather_code",
)
MAX_LOCATIONS_PER_REQUEST = 100


class ForecastRangeError(Exception):
    """The requested hours fall outside what the forecast offers."""


def _hour(unix: int) -> str:
    return datetime.fromtimestamp(unix, tz=UTC).strftime("%Y-%m-%dT%H:%M")


def _sum(a: Sequence[float | None], b: Sequence[float | None]) -> list[float | None]:
    return [None if x is None or y is None else x + y for x, y in zip(a, b, strict=True)]


def parse_location(item: dict[str, Any], start_unix: int, hours: int) -> HourlySeries:
    hourly = item["hourly"]
    times = hourly["time"]
    if len(times) != hours or times[0] != start_unix:
        raise UpstreamUnavailableError("Open-Meteo", "unexpected forecast window")
    return HourlySeries(
        start_unix=start_unix,
        wind_mph=hourly["wind_speed_10m"],
        gust_mph=hourly["wind_gusts_10m"],
        rain_in=_sum(hourly["rain"], hourly["showers"]),
        snow_in=hourly["snowfall"],
        temp_f=hourly["temperature_2m"],
        weather_code=hourly["weather_code"],
    )


class OpenMeteoForecast:
    name = "Open-Meteo"

    def __init__(self, client: HttpClient, api_key: str = "") -> None:
        self._client = client
        self._api_key = api_key

    def fetch(self, points: Sequence[LatLon], start_unix: int, end_unix: int) -> list[HourlySeries]:
        """Hourly series for ``points`` (same order), ``start..end`` inclusive, on the hour."""
        if not points:
            return []
        if len(points) > MAX_LOCATIONS_PER_REQUEST:
            raise ValueError(f"at most {MAX_LOCATIONS_PER_REQUEST} locations per request")
        params: dict[str, str] = {
            "latitude": ",".join(f"{p.lat:.4f}" for p in points),
            "longitude": ",".join(f"{p.lon:.4f}" for p in points),
            "hourly": ",".join(HOURLY_FIELDS),
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "temperature_unit": "fahrenheit",
            "timeformat": "unixtime",
            "timezone": "GMT",
            "start_hour": _hour(start_unix),
            "end_hour": _hour(end_unix),
        }
        if self._api_key:
            params["apikey"] = self._api_key
        try:
            data = self._client.get_json("/v1/forecast", params)
        except UpstreamRejectedError as exc:
            reason = exc.body.get("reason", "") if isinstance(exc.body, dict) else ""
            if "out of allowed range" in reason:
                raise ForecastRangeError(reason) from exc
            raise UpstreamUnavailableError(
                "Open-Meteo", reason or f"HTTP {exc.status_code}"
            ) from exc
        items = data if isinstance(data, list) else [data]  # one location → a bare object
        if len(items) != len(points):
            raise UpstreamUnavailableError("Open-Meteo", "wrong number of locations returned")
        hours = (end_unix - start_unix) // 3600 + 1
        return [parse_location(item, start_unix, hours) for item in items]
