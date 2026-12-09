"""Trip planning: routes → checkpoints → ETAs → weather → risk → recommendation (design doc §8)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any

from core.exceptions import ApiError
from modules.geocoding.service import GeocodingService
from modules.geocoding.types import Place
from modules.risk.recommend import (
    CoveredLevel,
    Recommendation,
    RouteMetrics,
    compute_metrics,
    recommend,
)
from modules.risk.rules import RiskAssessment, assess, risk_index
from modules.routing.service import Notice, RoutingService
from modules.routing.types import RawRoute
from modules.shared.geo import LatLon, haversine_mi, segment_miles, simplify
from modules.trips.checkpoints import (
    ALLOWED_INTERVALS_MI,
    Checkpoint,
    RouteTrack,
    sample_checkpoints,
)
from modules.trips.eta import (
    NO_HOS,
    HosPolicy,
    HosStop,
    cap_segment_seconds,
    cumulative,
    elapsed_seconds,
    hos_stops,
)
from modules.trips.heatmap import build_grid, validate_nodes
from modules.trips.regions import rules_for
from modules.trips.segments import risk_segments
from modules.weather.codes import describe
from modules.weather.sampling import (
    ForecastUnavailableError,
    HourlySeries,
    WeatherSample,
    sample_at,
    snap_to_cell,
)
from modules.weather.service import WeatherService

ROUTE_IDS = ("A", "B", "C")
SAME_LOCATION_MI = 1.0
SIMPLIFY_TOLERANCE_MI = 0.02  # ~30 m: invisible at any zoom a trip is viewed at
HEATMAP_HOURS = 48
# Prepared routes kept per worker: three trips' worth, about 1.5 MB each.
PREPARED_ROUTES = 9


@dataclass(frozen=True)
class PlaceInput:
    text: str
    point: LatLon | None  # set when the user picked a suggestion


@dataclass(frozen=True)
class TruckConfig:
    tare_lb: float
    max_mph: float
    max_trip_mi: float
    heatmap_max_nodes: int
    weather_max_points: int


@dataclass(frozen=True)
class PlanInput:
    origin: PlaceInput
    destination: PlaceInput
    departure: datetime
    load_lb: float
    interval_mi: int
    apply_hos: bool = True


@dataclass(frozen=True)
class _PreparedRoute:
    track: RouteTrack
    keep: list[int]  # indices of the simplified geometry's vertices (read-only)


@lru_cache(maxsize=PREPARED_ROUTES)
def _prepare(raw: RawRoute, max_mph: float) -> _PreparedRoute:
    """Per-vertex miles and driving time, and the simplified geometry, of a provider route.

    The plan's heaviest pure-Python work (a 1,000-mile route has ~10,000 vertices), and it
    depends only on the route: re-planning a trip with another departure, interval or rest
    setting gets the same routes from the routing cache, so the result is reused. The route
    itself is the key, so a changed route is never served stale work.
    """
    seg_miles = segment_miles(raw.points)
    seconds = cap_segment_seconds(seg_miles, raw.segment_seconds, max_mph)
    track = RouteTrack(raw.points, cumulative(seg_miles), cumulative(seconds))
    return _PreparedRoute(track, simplify(track.points, SIMPLIFY_TOLERANCE_MI))


@dataclass(frozen=True)
class _RoutePlan:
    route_id: str
    raw: RawRoute
    track: RouteTrack
    checkpoints: list[Checkpoint]
    eta_unix: list[float]
    stops: list[HosStop]
    total_seconds: float
    policy: HosPolicy
    keep: list[int]  # indices of the simplified geometry's vertices


def iso(unix: float) -> str:
    return datetime.fromtimestamp(round(unix), tz=UTC).isoformat().replace("+00:00", "Z")


def _coord(p: LatLon) -> list[float]:
    return [round(p.lon, 5), round(p.lat, 5)]


def _weather_missing(exc: Exception) -> ApiError:
    return ApiError(
        "UPSTREAM_UNAVAILABLE",
        f"Weather data is incomplete for this trip ({exc}). Please try again shortly.",
        status_code=502,
    )


class TripService:
    def __init__(
        self,
        geocoding: GeocodingService,
        routing: RoutingService,
        weather: WeatherService,
        config: TruckConfig,
    ) -> None:
        self.geocoding = geocoding
        self.routing = routing
        self.weather = weather
        self.config = config

    # --- inputs ---------------------------------------------------------------------------

    def _resolve(self, place: PlaceInput, field: str) -> Place:
        if place.point is not None:
            return Place(
                place.text or f"{place.point.lat:.4f}, {place.point.lon:.4f}",
                place.point.lat,
                place.point.lon,
            )
        return self.geocoding.resolve(place.text, field=field)

    # --- plan -----------------------------------------------------------------------------

    def plan(self, req: PlanInput) -> dict[str, Any]:
        with ThreadPoolExecutor(max_workers=2) as pool:
            origin_f = pool.submit(self._resolve, req.origin, "origin")
            dest_f = pool.submit(self._resolve, req.destination, "destination")
            origin, destination = origin_f.result(), dest_f.result()
        if haversine_mi(origin.point, destination.point) < SAME_LOCATION_MI:
            raise ApiError(
                "SAME_LOCATION", "Origin and destination are the same place.", field="destination"
            )

        notices: list[Notice] = []
        rules = rules_for(origin.point)
        gross_lb = req.load_lb + self.config.tare_lb
        # Checked only where a limit is modeled (US, EU); elsewhere nothing is claimed (§6.3).
        if rules.legal_gross_lb is not None and gross_lb > rules.legal_gross_lb:
            notices.append(Notice(
                "OVERWEIGHT",
                f"Load plus truck ({gross_lb:,.0f} lb) exceeds {rules.weight_limit_label}; "
                "an overweight permit is required.",
                gross_lb=gross_lb,
                limit_lb=rules.legal_gross_lb,
            ))  # fmt: skip
        if rules.assumed and req.apply_hos:
            notices.append(Notice(
                "RULES_ASSUMED",
                "Rest breaks follow US rules (11 h driving, 30 min break, 10 h off duty): this "
                "region has no common standard we model. Check the local rules.",
            ))  # fmt: skip
        routing = self.routing.get_routes(origin.point, destination.point, gross_weight_lb=gross_lb)
        notices.extend(routing.warnings)

        prepared = [(raw, _prepare(raw, self.config.max_mph)) for raw in routing.routes]
        if prepared[0][1].track.length_mi > self.config.max_trip_mi:
            raise ApiError(
                "TRIP_TOO_LONG",
                f"Trips are limited to {self.config.max_trip_mi:,.0f} miles; this one is "
                f"{prepared[0][1].track.length_mi:,.0f}.",
            )
        prepared = [(raw, p) for raw, p in prepared if p.track.length_mi <= self.config.max_trip_mi]

        policy: HosPolicy = rules.hos if req.apply_hos else NO_HOS
        departure = req.departure.timestamp()
        plans: list[_RoutePlan] = []
        for route_id, (raw, prep) in zip(ROUTE_IDS, prepared, strict=False):
            track = prep.track
            checkpoints = sample_checkpoints(track, req.interval_mi)
            plans.append(_RoutePlan(
                route_id=route_id,
                raw=raw,
                track=track,
                checkpoints=checkpoints,
                eta_unix=[departure + elapsed_seconds(cp.drive_s, policy) for cp in checkpoints],
                stops=hos_stops(track.total_drive_s, policy),
                total_seconds=elapsed_seconds(track.total_drive_s, policy),
                policy=policy,
                keep=prep.keep,
            ))  # fmt: skip

        positions = [cp.position for p in plans for cp in p.checkpoints]
        self._check_weather_budget(positions, req.interval_mi)
        latest = max(departure + p.total_seconds for p in plans)
        series = self.weather.series_for(positions, departure, latest)

        route_payloads: list[dict[str, Any]] = []
        metrics: list[RouteMetrics] = []
        for p in plans:
            payload, route_metrics = self._route_payload(p, series, req.load_lb, departure)
            route_payloads.append(payload)
            metrics.append(route_metrics)

        rec = recommend(metrics)
        rank = {route_id: i + 1 for i, route_id in enumerate(rec.ranking)}
        for payload in route_payloads:
            payload["rank"] = rank[payload["id"]]
            payload["recommended"] = payload["id"] == rec.route_id

        grid_routes = [[p.track.points[i] for i in p.keep] for p in plans]
        try:
            grid = build_grid(grid_routes, self.config.heatmap_max_nodes)
            heatmap_grid: dict[str, Any] | None = {
                "step_deg": grid.step_deg,
                "nodes": [list(n) for n in grid.nodes],
            }
        except ValueError:
            heatmap_grid = None
            notices.append(
                Notice("HEATMAP_UNAVAILABLE", "The weather heatmap is unavailable for this trip.")
            )

        return {
            "origin": {"label": origin.label, "lat": origin.lat, "lon": origin.lon},
            "destination": {
                "label": destination.label,
                "lat": destination.lat,
                "lon": destination.lon,
            },
            "departure": iso(departure),
            "load_lb": req.load_lb,
            "interval_mi": req.interval_mi,
            "apply_hos": req.apply_hos,
            "driving_rules": rules.region.value,
            "provider": routing.provider,
            "truck_aware": routing.truck_aware,
            "routes": sorted(route_payloads, key=lambda r: r["id"]),
            "recommendation": self._recommendation_payload(rec),
            "heatmap_grid": heatmap_grid,
            "warnings": [
                {
                    "code": n.code,
                    "message": n.message,
                    "gross_lb": n.gross_lb,
                    "limit_lb": n.limit_lb,
                }
                for n in notices
            ],
        }

    def _check_weather_budget(self, positions: list[LatLon], interval_mi: int) -> None:
        """Refuse up front rather than fail halfway on the forecast provider's per-minute limit."""
        cells = len({snap_to_cell(p) for p in positions})
        if cells <= self.config.weather_max_points:
            return
        wider = [i for i in ALLOWED_INTERVALS_MI if i > interval_mi]
        hint = f"Choose {wider[0]}-mile spacing or wider." if wider else "Choose a shorter trip."
        raise ApiError(
            "INTERVAL_TOO_FINE",
            f"At {interval_mi}-mile spacing this trip needs {cells} weather points; the free "
            f"forecast service allows {self.config.weather_max_points} per trip. {hint}",
            field="interval_mi",
        )

    def _route_payload(
        self,
        p: _RoutePlan,
        series: dict[LatLon, HourlySeries],
        load_lb: float,
        departure: float,
    ) -> tuple[dict[str, Any], RouteMetrics]:
        checkpoint_payloads: list[dict[str, Any]] = []
        covered: list[CoveredLevel] = []
        ranges = []
        for cp, eta in zip(p.checkpoints, p.eta_unix, strict=True):
            try:
                sample = sample_at(series[snap_to_cell(cp.position)], eta)
            except (ForecastUnavailableError, KeyError) as exc:
                raise _weather_missing(exc) from exc
            risk = assess(
                wind_mph=sample.wind_mph,
                rain_in_hr=sample.rain_in_hr,
                snow_in_hr=sample.snow_in_hr,
                load_lb=load_lb,
            )
            covered.append(CoveredLevel(risk.level, cp.coverage_mi))
            ranges.append((cp.coverage_start_mi, cp.coverage_end_mi, risk.level))
            checkpoint_payloads.append(self._checkpoint_payload(cp, eta, sample, risk))

        route_metrics = compute_metrics(
            p.route_id, p.track.length_mi, round(p.total_seconds), covered
        )
        points = [p.track.points[i] for i in p.keep]
        miles = [p.track.miles[i] for i in p.keep]
        offsets = [round(elapsed_seconds(p.track.drive_s[i], p.policy)) for i in p.keep]
        segments = risk_segments(points, miles, ranges)
        worst = max(range(len(covered)), key=lambda i: (covered[i].level, -i))

        payload: dict[str, Any] = {
            "id": p.route_id,
            "via": p.raw.via,
            "distance_mi": route_metrics.distance_mi,
            "drive_seconds": round(p.track.total_drive_s),
            "total_seconds": round(p.total_seconds),
            "arrival": iso(departure + p.total_seconds),
            "geometry": [_coord(pt) for pt in points],
            "vertex_offsets_s": offsets,
            "risk_segments": [
                {"level": int(s.level), "coords": [_coord(pt) for pt in s.points]} for s in segments
            ],
            "checkpoints": checkpoint_payloads,
            "stops": [self._stop_payload(p, stop, departure) for stop in p.stops],
            "metrics": {
                "miles_by_level": {
                    level.name.lower(): miles
                    for level, miles in route_metrics.miles_by_level.items()
                },
                "avg_risk": route_metrics.avg_risk,
                "max_level": int(route_metrics.max_level),
                "worst_checkpoint_seq": worst,
            },
        }
        return payload, route_metrics

    @staticmethod
    def _checkpoint_payload(
        cp: Checkpoint, eta: float, sample: WeatherSample, risk: RiskAssessment
    ) -> dict[str, Any]:
        return {
            "seq": cp.seq,
            "mile": round(cp.mile, 1),
            "lat": round(cp.position.lat, 5),
            "lon": round(cp.position.lon, 5),
            "eta": iso(eta),
            "coverage_mi": [round(cp.coverage_start_mi, 2), round(cp.coverage_end_mi, 2)],
            "weather": {
                "wind_mph": sample.wind_mph,
                "gust_mph": sample.gust_mph,
                "rain_in_hr": sample.rain_in_hr,
                "snow_in_hr": sample.snow_in_hr,
                "temp_f": sample.temp_f,
                "code": sample.weather_code,
                "summary": describe(sample.weather_code),
            },
            "level": int(risk.level),
            "dominant": risk.dominant.value,
            "factors": [
                {
                    "condition": f.condition.value,
                    "value": f.value,
                    "level": int(f.level),
                    "rule": f.rule.value,
                }
                for f in risk.factors
            ],
        }

    @staticmethod
    def _stop_payload(p: _RoutePlan, stop: HosStop, departure: float) -> dict[str, Any]:
        mile = p.track.mile_at_drive_s(stop.drive_s)
        position = p.track.position_at_mile(mile)
        return {
            "type": stop.type.value,
            "mile": round(mile, 1),
            "lat": round(position.lat, 5),
            "lon": round(position.lon, 5),
            "start": iso(departure + stop.start_s),
            "end": iso(departure + stop.end_s),
        }

    @staticmethod
    def _recommendation_payload(rec: Recommendation) -> dict[str, Any]:
        return {
            "route_id": rec.route_id,
            "verdict": rec.verdict.value,
            "criterion": rec.criterion.value,
            "reason": rec.reason,
            "runner_up_id": rec.runner_up_id,
            "winner_value": rec.winner_value,
            "runner_up_value": rec.runner_up_value,
            "ranking": list(rec.ranking),
        }

    # --- heatmap --------------------------------------------------------------------------

    def heatmap(
        self, *, step_deg: float, nodes: list[list[float]], departure: datetime, load_lb: float
    ) -> dict[str, Any]:
        try:
            clean = validate_nodes(step_deg, nodes, self.config.heatmap_max_nodes)
        except ValueError as exc:
            raise ApiError("VALIDATION_ERROR", str(exc), field="nodes", status_code=400) from exc
        start = int(departure.timestamp()) // 3600 * 3600
        end = start + HEATMAP_HOURS * 3600
        points = [LatLon(lat, lon) for lon, lat in clean]
        series = self.weather.series_for(points, start, end)
        values: list[list[float]] = []
        for point in points:
            s = series[snap_to_cell(point)]
            row = []
            for h in range(HEATMAP_HOURS + 1):
                try:
                    sample = sample_at(s, start + h * 3600)
                except ForecastUnavailableError as exc:
                    raise _weather_missing(exc) from exc
                row.append(risk_index(
                    wind_mph=sample.wind_mph, rain_in_hr=sample.rain_in_hr,
                    snow_in_hr=sample.snow_in_hr, load_lb=load_lb,
                ))  # fmt: skip
            values.append(row)
        return {
            "start": start,
            "hours": HEATMAP_HOURS + 1,
            "step_deg": step_deg,
            "nodes": [list(n) for n in clean],
            "values": values,
        }
