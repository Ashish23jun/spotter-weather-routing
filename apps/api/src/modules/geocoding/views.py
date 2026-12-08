"""GET /api/v1/geocode?q= — place suggestions for the origin and destination inputs."""

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from config import services
from core.schema import error_responses
from modules.trips.serializers import PlaceSerializer


class GeocodeQuerySerializer(serializers.Serializer[dict[str, Any]]):
    q = serializers.CharField(min_length=2, max_length=200, trim_whitespace=True)
    limit = serializers.IntegerField(min_value=1, max_value=10, default=5)


class GeocodeResponseSerializer(serializers.Serializer[dict[str, Any]]):
    results = PlaceSerializer(many=True)


class GeocodeView(APIView):
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "geocode"

    @extend_schema(
        operation_id="geocode",
        parameters=[GeocodeQuerySerializer],
        responses={200: GeocodeResponseSerializer, **error_responses(400, 429, 502, 503, 504)},
        summary="Places in the contiguous US matching the query.",
    )
    def get(self, request: Request) -> Response:
        query = GeocodeQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        places = services.geocoding_service().search(
            query.validated_data["q"], limit=query.validated_data["limit"]
        )
        return Response(
            {"results": [{"label": p.label, "lat": p.lat, "lon": p.lon} for p in places]}
        )
