"""POST /api/v1/plan and POST /api/v1/heatmap."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from config import services
from core.schema import error_responses
from modules.shared.geo import LatLon
from modules.trips.serializers import (
    HeatmapRequestSerializer,
    HeatmapResponseSerializer,
    PlanRequestSerializer,
    PlanResponseSerializer,
)
from modules.trips.service import PlaceInput, PlanInput


def _place(data: dict[str, object]) -> PlaceInput:
    lat, lon = data.get("lat"), data.get("lon")
    point = (
        LatLon(float(lat), float(lon))
        if isinstance(lat, float) and isinstance(lon, float)
        else None
    )
    return PlaceInput(text=str(data["text"]), point=point)


class PlanView(APIView):
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "plan"

    @extend_schema(
        operation_id="plan",
        request=PlanRequestSerializer,
        responses={200: PlanResponseSerializer, **error_responses(400, 422, 429, 502, 503, 504)},
        summary="Three route options with weather risk along each, and a recommendation.",
    )
    def post(self, request: Request) -> Response:
        serializer = PlanRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        plan = services.trip_service().plan(
            PlanInput(
                origin=_place(data["origin"]),
                destination=_place(data["destination"]),
                departure=data["departure"],
                load_lb=data["load_lb"],
                interval_mi=int(data["interval_mi"]),
                apply_hos=data["apply_hos"],
            )
        )
        return Response(plan)


class HeatmapView(APIView):
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "heatmap"

    @extend_schema(
        operation_id="heatmap",
        request=HeatmapRequestSerializer,
        responses={200: HeatmapResponseSerializer, **error_responses(400, 422, 429, 502, 503, 504)},
        summary="Hourly risk index (0–48 h) for the grid nodes returned by /plan.",
    )
    def post(self, request: Request) -> Response:
        serializer = HeatmapRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        result = services.trip_service().heatmap(
            step_deg=float(data["step_deg"]),
            nodes=data["nodes"],
            departure=data["departure"],
            load_lb=data["load_lb"],
        )
        return Response(result)
