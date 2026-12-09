"""Route options: provider choice, fallback, and guaranteed-distinct alternates (§6.6, §7.2)."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from core import cache
from core.exceptions import ApiError
from core.http import UpstreamRejectedError, UpstreamTimeoutError, UpstreamUnavailableError
from modules.routing.alternates import is_distinct, select_distinct, via_candidates
from modules.routing.types import DistanceLimitError, NoRouteError, RawRoute, RoutingProvider
from modules.shared.geo import LatLon, haversine_mi

logger = logging.getLogger("api.routing")

TARGET_ROUTES = 3
# The public Valhalla server rejects trips whose straight-line span exceeds 1,500 km (932 mi).
TRUCK_ROUTER_MAX_STRAIGHT_MI = 930.0  # just under the limit; error 154 still falls back
VIA_WORKERS = 2
CACHE_TTL_S = 3600
FALLBACK_CACHE_TTL_S = 5 * 60  # retry the truck router soon after an outage
WEIGHT_BUCKET_LB = 1000

UPSTREAM_ERRORS = (UpstreamUnavailableError, UpstreamTimeoutError, UpstreamRejectedError)


@dataclass(frozen=True)
class Notice:
    code: str
    message: str
    # Weight notices also carry their numbers, so a client can show them in its own units.
    gross_lb: float | None = None
    limit_lb: float | None = None


@dataclass(frozen=True)
class RoutingResult:
    routes: list[RawRoute]
    provider: str
    truck_aware: bool
    warnings: list[Notice] = field(default_factory=list)


def _no_route() -> ApiError:
    return ApiError(
        "NO_ROUTE",
        "No road connects these places. They may be separated by sea, or one may be away from "
        "any road; try a point on a nearby road.",
    )


class RoutingService:
    def __init__(self, truck_router: RoutingProvider, car_router: RoutingProvider) -> None:
        self.truck_router = truck_router
        self.car_router = car_router

    def get_routes(self, origin: LatLon, dest: LatLon, *, gross_weight_lb: float) -> RoutingResult:
        weight_bucket = round(gross_weight_lb / WEIGHT_BUCKET_LB) * WEIGHT_BUCKET_LB
        key = cache.make_key(
            "routes", round(origin.lat, 4), round(origin.lon, 4), round(dest.lat, 4),
            round(dest.lon, 4), weight_bucket,
        )  # fmt: skip
        cached = cache.get(key)
        if isinstance(cached, RoutingResult):
            return cached
        result = self._get_routes(origin, dest, float(weight_bucket))
        fell_back = any(n.code == "PROVIDER_FALLBACK" for n in result.warnings)
        cache.put(key, result, FALLBACK_CACHE_TTL_S if fell_back else CACHE_TTL_S)
        return result

    def _get_routes(self, origin: LatLon, dest: LatLon, gross_weight_lb: float) -> RoutingResult:
        warnings: list[Notice] = []
        provider = self.truck_router
        if haversine_mi(origin, dest) > TRUCK_ROUTER_MAX_STRAIGHT_MI:
            provider = self.car_router
            warnings.append(Notice(
                "NO_TRUCK_PROFILE",
                "This trip is longer than the truck router supports, so routes use the general "
                "road network (truck speeds and rest breaks still apply; weight limits do not).",
            ))  # fmt: skip

        try:
            candidates = provider.routes(
                origin, dest, gross_weight_lb=gross_weight_lb, alternates=TARGET_ROUTES - 1
            )
        except NoRouteError as exc:
            if provider is self.car_router:
                raise _no_route() from exc
            # Truck restrictions can leave no legal path near an end point while roads exist.
            logger.info("no truck route (%s); trying %s", exc, self.car_router.name)
            provider = self.car_router
            warnings.append(Notice(
                "NO_TRUCK_ROUTE",
                "No truck-legal route reaches one of these points, so routes use the general "
                "road network. Check access for heavy vehicles near the start and end.",
            ))  # fmt: skip
            candidates = self._car_routes(origin, dest, gross_weight_lb)
        except (DistanceLimitError, *UPSTREAM_ERRORS) as exc:
            if provider is self.car_router:
                raise
            logger.warning(
                "truck router failed (%s); falling back to %s", exc, self.car_router.name
            )
            provider = self.car_router
            warnings.append(Notice(
                "PROVIDER_FALLBACK",
                "The truck router is unavailable, so routes use the general road network "
                "(truck speeds and rest breaks still apply; weight limits do not).",
            ))  # fmt: skip
            candidates = self._car_routes(origin, dest, gross_weight_lb)

        routes = select_distinct(candidates, TARGET_ROUTES)
        if len(routes) < TARGET_ROUTES:
            routes = self._add_via_routes(provider, origin, dest, gross_weight_lb, routes)
        if len(routes) < TARGET_ROUTES:
            warnings.append(Notice(
                "FEWER_ROUTES",
                "Only one distinct route exists for this trip."
                if len(routes) == 1
                else f"Only {len(routes)} distinct routes exist for this trip.",
            ))  # fmt: skip
        return RoutingResult(routes, provider.name, provider.truck_aware, warnings)

    def _car_routes(self, origin: LatLon, dest: LatLon, gross_weight_lb: float) -> list[RawRoute]:
        try:
            return self.car_router.routes(
                origin, dest, gross_weight_lb=gross_weight_lb, alternates=TARGET_ROUTES - 1
            )
        except NoRouteError as exc:
            raise _no_route() from exc

    def _add_via_routes(
        self,
        provider: RoutingProvider,
        origin: LatLon,
        dest: LatLon,
        gross_weight_lb: float,
        routes: list[RawRoute],
    ) -> list[RawRoute]:
        vias = via_candidates(origin, dest, routes[0].points)

        def attempt(via: LatLon) -> RawRoute | None:
            try:
                return provider.routes(origin, dest, gross_weight_lb=gross_weight_lb, via=via)[0]
            except (NoRouteError, DistanceLimitError, *UPSTREAM_ERRORS) as exc:
                logger.info("via route through %s failed: %s", via, exc)
                return None

        with ThreadPoolExecutor(max_workers=VIA_WORKERS) as pool:
            results = list(pool.map(attempt, vias))
        kept = list(routes)
        for candidate in results:  # in offset order, so the smallest detours win
            if len(kept) == TARGET_ROUTES:
                break
            if candidate is not None and is_distinct(candidate, kept):
                kept.append(candidate)
        return select_distinct(kept, TARGET_ROUTES)
