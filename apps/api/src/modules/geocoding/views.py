"""Place search and naming for the origin and destination inputs.

* ``GET /api/v1/geocode?q=&lat=&lon=`` — suggestions anywhere, nearby ones first.
* ``GET /api/v1/reverse-geocode?lat=&lon=`` — a name for the user's location or a map tap.
"""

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
from modules.shared.geo import LatLon
from modules.trips.serializers import PlaceSerializer


def _point(data: dict[str, Any]) -> LatLon | None:
    return LatLon(data["lat"], data["lon"]) if "lat" in data else None


class GeocodeQuerySerializer(serializers.Serializer[dict[str, Any]]):
    q = serializers.CharField(min_length=2, max_length=200, trim_whitespace=True)
    limit = serializers.IntegerField(min_value=1, max_value=10, default=5)
    lat = serializers.FloatField(
        min_value=-90, max_value=90, required=False, help_text="Rank places near here first."
    )
    lon = serializers.FloatField(min_value=-180, max_value=180, required=False)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if ("lat" in attrs) != ("lon" in attrs):
            raise serializers.ValidationError("Give both lat and lon, or neither.")
        return attrs


class GeocodeResponseSerializer(serializers.Serializer[dict[str, Any]]):
    results = PlaceSerializer(many=True)
    limited = serializers.BooleanField(
        help_text="Street and address search is down: only cities and towns were searched."
    )


class ReverseGeocodeQuerySerializer(serializers.Serializer[dict[str, Any]]):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)


class GeocodeView(APIView):
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "geocode"

    @extend_schema(
        operation_id="geocode",
        parameters=[GeocodeQuerySerializer],
        responses={200: GeocodeResponseSerializer, **error_responses(400, 429, 502, 503, 504)},
        summary="Places anywhere matching the query, nearby ones first when lat/lon are given.",
    )
    def get(self, request: Request) -> Response:
        query = GeocodeQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        data = query.validated_data
        found = services.geocoding_service().search_result(
            data["q"], limit=data["limit"], near=_point(data)
        )
        return Response(
            {
                "results": [{"label": p.label, "lat": p.lat, "lon": p.lon} for p in found.places],
                "limited": found.limited,
            }
        )


class ReverseGeocodeView(APIView):
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "geocode"

    @extend_schema(
        operation_id="reverseGeocode",
        parameters=[ReverseGeocodeQuerySerializer],
        responses={200: PlaceSerializer, **error_responses(400, 429)},
        summary="A name for a point. Falls back to its coordinates; never fails upstream.",
    )
    def get(self, request: Request) -> Response:
        query = ReverseGeocodeQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        data = query.validated_data
        place = services.geocoding_service().reverse(LatLon(data["lat"], data["lon"]))
        return Response({"label": place.label, "lat": place.lat, "lon": place.lon})
