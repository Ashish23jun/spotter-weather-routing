"""Request validation and response schemas for /plan and /heatmap (design doc §10.2–10.3).

Response serializers are only used to describe the schema (OpenAPI → typed client); the
service builds plain dicts that match them, and the API tests check that they do.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.utils import timezone
from drf_spectacular.utils import extend_schema_serializer
from rest_framework import serializers

from modules.risk.recommend import Criterion, Verdict
from modules.risk.rules import Condition, Rule
from modules.trips.checkpoints import ALLOWED_INTERVALS_MI
from modules.trips.eta import StopType
from modules.trips.heatmap import ALLOWED_STEPS_DEG
from modules.trips.regions import RulesRegion

MAX_LOAD_LB = 80_000
DEPARTURE_GRACE = timedelta(minutes=15)
DEPARTURE_MAX_AHEAD = timedelta(days=7)
CONDITION_CHOICES = [c.value for c in Condition]  # named once in the schema (settings)


def _coord_list(**kwargs: Any) -> serializers.ListField:
    return serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2),
        **kwargs,
    )


def validate_departure(value: Any) -> Any:
    now = timezone.now()
    if value < now - DEPARTURE_GRACE:
        raise serializers.ValidationError("Departure can't be in the past.")
    if value > now + DEPARTURE_MAX_AHEAD:
        raise serializers.ValidationError("Departure must be within the next 7 days.")
    return value


# --- requests ------------------------------------------------------------------------------


class PlaceInputSerializer(serializers.Serializer[dict[str, Any]]):
    text = serializers.CharField(max_length=200, allow_blank=True, default="", trim_whitespace=True)
    lat = serializers.FloatField(min_value=-90, max_value=90, required=False)
    lon = serializers.FloatField(min_value=-180, max_value=180, required=False)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        has_lat, has_lon = "lat" in attrs, "lon" in attrs
        if has_lat != has_lon:
            raise serializers.ValidationError("Give both lat and lon, or neither.")
        if not has_lat and len(attrs["text"]) < 2:
            raise serializers.ValidationError("Enter a place name.")
        return attrs


@extend_schema_serializer(component_name="Plan")  # → PlanRequest in the schema
class PlanRequestSerializer(serializers.Serializer[dict[str, Any]]):
    origin = PlaceInputSerializer()
    destination = PlaceInputSerializer()
    departure = serializers.DateTimeField(validators=[validate_departure])
    load_lb = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LB)
    interval_mi = serializers.ChoiceField(choices=list(ALLOWED_INTERVALS_MI), default=25)
    apply_hos = serializers.BooleanField(default=True)


@extend_schema_serializer(component_name="Heatmap")  # → HeatmapRequest
class HeatmapRequestSerializer(serializers.Serializer[dict[str, Any]]):
    step_deg = serializers.ChoiceField(choices=list(ALLOWED_STEPS_DEG))
    nodes = _coord_list(min_length=1, help_text="Grid nodes as [lon, lat], from plan.heatmap_grid.")
    departure = serializers.DateTimeField(validators=[validate_departure])
    load_lb = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LB)


# --- responses (schema only) ---------------------------------------------------------------


class PlaceSerializer(serializers.Serializer[dict[str, Any]]):
    # DRF's metaclass moves declared fields off the class, so shadowing Field.label is safe.
    label = serializers.CharField()  # type: ignore[assignment]
    lat = serializers.FloatField()
    lon = serializers.FloatField()


class WeatherSerializer(serializers.Serializer[dict[str, Any]]):
    wind_mph = serializers.FloatField()
    gust_mph = serializers.FloatField()
    rain_in_hr = serializers.FloatField()
    snow_in_hr = serializers.FloatField()
    temp_f = serializers.FloatField()
    code = serializers.IntegerField()
    summary = serializers.CharField()


class FactorSerializer(serializers.Serializer[dict[str, Any]]):
    condition = serializers.ChoiceField(choices=CONDITION_CHOICES)
    value = serializers.FloatField()
    level = serializers.IntegerField(min_value=0, max_value=4)
    rule = serializers.ChoiceField(choices=[r.value for r in Rule])


class CheckpointSerializer(serializers.Serializer[dict[str, Any]]):
    seq = serializers.IntegerField()
    mile = serializers.FloatField()
    lat = serializers.FloatField()
    lon = serializers.FloatField()
    eta = serializers.DateTimeField()
    coverage_mi = serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2)
    weather = WeatherSerializer()
    level = serializers.IntegerField(min_value=0, max_value=4)
    dominant = serializers.ChoiceField(choices=CONDITION_CHOICES)
    factors = FactorSerializer(many=True)


class StopSerializer(serializers.Serializer[dict[str, Any]]):
    type = serializers.ChoiceField(choices=[t.value for t in StopType])
    mile = serializers.FloatField()
    lat = serializers.FloatField()
    lon = serializers.FloatField()
    start = serializers.DateTimeField()
    end = serializers.DateTimeField()


class RiskSegmentSerializer(serializers.Serializer[dict[str, Any]]):
    level = serializers.IntegerField(min_value=0, max_value=4)
    coords = _coord_list()


class MilesByLevelSerializer(serializers.Serializer[dict[str, Any]]):
    low = serializers.FloatField()
    moderate = serializers.FloatField()
    high = serializers.FloatField()
    severe = serializers.FloatField()
    no_travel = serializers.FloatField()


class RouteMetricsSerializer(serializers.Serializer[dict[str, Any]]):
    miles_by_level = MilesByLevelSerializer()
    avg_risk = serializers.FloatField()
    max_level = serializers.IntegerField(min_value=0, max_value=4)
    worst_checkpoint_seq = serializers.IntegerField()


class RouteSerializer(serializers.Serializer[dict[str, Any]]):
    id = serializers.CharField()
    via = serializers.CharField()
    distance_mi = serializers.FloatField()
    drive_seconds = serializers.IntegerField()
    total_seconds = serializers.IntegerField()
    arrival = serializers.DateTimeField()
    geometry = _coord_list(help_text="Simplified route line as [lon, lat].")
    vertex_offsets_s = serializers.ListField(
        child=serializers.IntegerField(), help_text="Seconds after departure at each vertex."
    )
    risk_segments = RiskSegmentSerializer(many=True)
    checkpoints = CheckpointSerializer(many=True)
    stops = StopSerializer(many=True)
    metrics = RouteMetricsSerializer()
    rank = serializers.IntegerField()
    recommended = serializers.BooleanField()


class RecommendationSerializer(serializers.Serializer[dict[str, Any]]):
    route_id = serializers.CharField()
    verdict = serializers.ChoiceField(choices=[v.value for v in Verdict])
    criterion = serializers.ChoiceField(choices=[c.value for c in Criterion])
    reason = serializers.CharField()
    runner_up_id = serializers.CharField(allow_null=True)
    winner_value = serializers.FloatField(allow_null=True)
    runner_up_value = serializers.FloatField(allow_null=True)
    ranking = serializers.ListField(child=serializers.CharField())


class HeatmapGridSerializer(serializers.Serializer[dict[str, Any]]):
    step_deg = serializers.FloatField()
    nodes = _coord_list()


class NoticeSerializer(serializers.Serializer[dict[str, Any]]):
    code = serializers.CharField()
    message = serializers.CharField(
        help_text="In US units; a client may rebuild it from the numbers."
    )
    gross_lb = serializers.FloatField(
        allow_null=True, help_text="Load plus truck, on weight notices; otherwise null."
    )
    limit_lb = serializers.FloatField(
        allow_null=True,
        help_text="The legal gross weight it exceeds, on OVERWEIGHT; otherwise null.",
    )


class PlanResponseSerializer(serializers.Serializer[dict[str, Any]]):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure = serializers.DateTimeField()
    load_lb = serializers.FloatField()
    interval_mi = serializers.IntegerField()
    apply_hos = serializers.BooleanField()
    driving_rules = serializers.ChoiceField(
        choices=[r.value for r in RulesRegion],
        help_text="Whose rest-break and weight rules apply, from where the trip starts.",
    )
    provider = serializers.CharField()
    truck_aware = serializers.BooleanField()
    routes = RouteSerializer(many=True)
    recommendation = RecommendationSerializer()
    heatmap_grid = HeatmapGridSerializer(allow_null=True)
    warnings = NoticeSerializer(many=True)


class HeatmapResponseSerializer(serializers.Serializer[dict[str, Any]]):
    start = serializers.IntegerField(help_text="Unix seconds of hour 0.")
    hours = serializers.IntegerField()
    step_deg = serializers.FloatField()
    nodes = _coord_list()
    values = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField()),
        help_text="One row per node: the 0–4 risk index for each hour.",
    )
