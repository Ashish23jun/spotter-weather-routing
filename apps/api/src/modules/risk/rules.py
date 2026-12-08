"""Weather risk classification. Implements design doc §5 one-to-one.

Interpretations of the brief (each is a decision in design doc §22):

* Bands include their lower bound and exclude their upper bound; "No Travel" is strict
  (``>``) for rain and snow because the brief says ``>1.00`` / ``>3.0``, and inclusive for wind
  because the brief says ``≥55`` (D-14).
* Values are rounded to the precision shown in the UI *before* classification, so the label
  always matches the number the driver sees (D-15).
* Load rules apply to the wind level only and use the cargo weight, exactly as written (D-16).
* A checkpoint's level is the worst of its wind, rain and snow levels (§5.4).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from enum import IntEnum, StrEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return _LABELS[self]


_LABELS = {
    RiskLevel.LOW: "Low",
    RiskLevel.MODERATE: "Moderate",
    RiskLevel.HIGH: "High",
    RiskLevel.SEVERE: "Severe",
    RiskLevel.NO_TRAVEL: "No Travel",
}


class Condition(StrEnum):
    WIND = "wind"
    RAIN = "rain"
    SNOW = "snow"


class Rule(StrEnum):
    """Which rule produced a factor's level (shown to the driver as the explanation)."""

    THRESHOLD = "THRESHOLD"
    LOAD_WIND_45_54_OVER_30000_LB = "LOAD_WIND_45_54_OVER_30000_LB"
    LOAD_WIND_35_44_OVER_40000_LB = "LOAD_WIND_35_44_OVER_40000_LB"


@dataclass(frozen=True, slots=True)
class Thresholds:
    """Lower bounds of Moderate, High, Severe and No Travel for one condition."""

    moderate: float
    high: float
    severe: float
    no_travel: float
    no_travel_strict: bool  # True: No Travel when value > no_travel; False: when >=

    def classify(self, value: float) -> RiskLevel:
        if value > self.no_travel or (not self.no_travel_strict and value == self.no_travel):
            return RiskLevel.NO_TRAVEL
        if value >= self.severe:
            return RiskLevel.SEVERE
        if value >= self.high:
            return RiskLevel.HIGH
        if value >= self.moderate:
            return RiskLevel.MODERATE
        return RiskLevel.LOW

    def index(self, value: float) -> float:
        """Piecewise-linear 0–4 index through the band edges (design doc §5.5)."""
        edges = (0.0, self.moderate, self.high, self.severe, self.no_travel)
        if value >= edges[-1]:
            return 4.0
        for level in range(4):
            lo, hi = edges[level], edges[level + 1]
            if value < hi:
                return level + (value - lo) / (hi - lo)
        return 4.0  # pragma: no cover - unreachable, loop covers every value < edges[-1]


# Design doc §5.2. Units: mph, in/hr, in/hr.
WIND = Thresholds(moderate=25, high=35, severe=45, no_travel=55, no_travel_strict=False)
RAIN = Thresholds(moderate=0.10, high=0.25, severe=0.50, no_travel=1.00, no_travel_strict=True)
SNOW = Thresholds(moderate=0.5, high=1.0, severe=2.0, no_travel=3.0, no_travel_strict=True)

# Design doc §5.3.
LOAD_NO_TRAVEL_WIND_MPH = (45.0, 55.0)  # [lo, hi)
LOAD_NO_TRAVEL_OVER_LB = 30_000
LOAD_SEVERE_WIND_MPH = (35.0, 45.0)  # [lo, hi)
LOAD_SEVERE_OVER_LB = 40_000

WIND_DECIMALS = 1
PRECIP_DECIMALS = 2


def round_half_up(value: float, decimals: int) -> float:
    """Round like a person would (0.125 → 0.13), avoiding float and banker's rounding."""
    quantum = Decimal(1).scaleb(-decimals)
    return float(Decimal(repr(value)).quantize(quantum, rounding=ROUND_HALF_UP))


def round_wind(mph: float) -> float:
    return round_half_up(mph, WIND_DECIMALS)


def round_precip(in_per_hr: float) -> float:
    return round_half_up(in_per_hr, PRECIP_DECIMALS)


@dataclass(frozen=True, slots=True)
class Factor:
    condition: Condition
    value: float  # rounded, in display units
    level: RiskLevel
    rule: Rule


@dataclass(frozen=True, slots=True)
class RiskAssessment:
    level: RiskLevel
    factors: tuple[Factor, ...]  # always wind, rain, snow in that order
    dominant: Condition  # the factor that set the level (first in order on ties)


def _check(name: str, value: float) -> float:
    if value is None or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    if value < 0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return value


def classify_wind(mph: float, load_lb: float) -> tuple[RiskLevel, Rule]:
    """Wind level after the load rules. ``mph`` must already be rounded."""
    level = WIND.classify(mph)
    lo, hi = LOAD_NO_TRAVEL_WIND_MPH
    if lo <= mph < hi and load_lb > LOAD_NO_TRAVEL_OVER_LB:
        return RiskLevel.NO_TRAVEL, Rule.LOAD_WIND_45_54_OVER_30000_LB
    lo, hi = LOAD_SEVERE_WIND_MPH
    if lo <= mph < hi and load_lb > LOAD_SEVERE_OVER_LB:
        return RiskLevel.SEVERE, Rule.LOAD_WIND_35_44_OVER_40000_LB
    return level, Rule.THRESHOLD


def assess(
    *, wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float
) -> RiskAssessment:
    """Classify one checkpoint (design doc §5.2–§5.4)."""
    _check("load_lb", load_lb)
    wind = round_wind(_check("wind_mph", wind_mph))
    rain = round_precip(_check("rain_in_hr", rain_in_hr))
    snow = round_precip(_check("snow_in_hr", snow_in_hr))

    wind_level, wind_rule = classify_wind(wind, load_lb)
    factors = (
        Factor(Condition.WIND, wind, wind_level, wind_rule),
        Factor(Condition.RAIN, rain, RAIN.classify(rain), Rule.THRESHOLD),
        Factor(Condition.SNOW, snow, SNOW.classify(snow), Rule.THRESHOLD),
    )
    dominant = max(factors, key=lambda f: f.level)  # max() keeps the first on ties
    return RiskAssessment(level=dominant.level, factors=factors, dominant=dominant.condition)


def risk_index(*, wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float) -> float:
    """Continuous 0–4 index for the heatmap; ``floor(index)`` equals the discrete level (§5.5)."""
    assessment = assess(
        wind_mph=wind_mph, rain_in_hr=rain_in_hr, snow_in_hr=snow_in_hr, load_lb=load_lb
    )
    wind, rain, snow = (f.value for f in assessment.factors)
    raw = max(WIND.index(wind), RAIN.index(rain), SNOW.index(snow))
    level = int(assessment.level)
    clamped = min(max(raw, level), min(level + 0.99, 4.0))
    return round_half_up(clamped, 2)


def worst(levels: Sequence[RiskLevel]) -> RiskLevel:
    return max(levels, default=RiskLevel.LOW)
