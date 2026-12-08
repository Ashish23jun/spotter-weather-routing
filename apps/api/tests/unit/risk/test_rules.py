"""Boundary tests for design doc §5. Each row is one edge of the brief's risk table."""

import math

import pytest

from modules.risk.rules import (
    Condition,
    RiskLevel,
    Rule,
    assess,
    classify_wind,
    risk_index,
    round_half_up,
    worst,
)

L, M, H, S, N = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)
LIGHT_LOAD = 10_000


def level_for(
    *, wind: float = 0, rain: float = 0, snow: float = 0, load: float = LIGHT_LOAD
) -> RiskLevel:
    return assess(wind_mph=wind, rain_in_hr=rain, snow_in_hr=snow, load_lb=load).level


# --- §5.2 thresholds -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mph", "expected"),
    [
        (0, L), (24.9, L), (25.0, M), (34.9, M), (35.0, H), (44.9, H),
        (45.0, S), (54.9, S), (55.0, N), (80.0, N),
    ],
)  # fmt: skip
def test_wind_thresholds(mph: float, expected: RiskLevel) -> None:
    assert level_for(wind=mph) == expected


@pytest.mark.parametrize(
    ("in_hr", "expected"),
    [
        (0, L), (0.09, L), (0.10, M), (0.24, M), (0.25, H), (0.49, H),
        (0.50, S), (1.00, S), (1.01, N), (2.5, N),
    ],
)  # fmt: skip
def test_rain_thresholds(in_hr: float, expected: RiskLevel) -> None:
    assert level_for(rain=in_hr) == expected


@pytest.mark.parametrize(
    ("in_hr", "expected"),
    [
        (0, L), (0.49, L), (0.50, M), (0.99, M), (1.00, H), (1.99, H),
        (2.00, S), (3.00, S), (3.01, N), (6.0, N),
    ],
)  # fmt: skip
def test_snow_thresholds(in_hr: float, expected: RiskLevel) -> None:
    assert level_for(snow=in_hr) == expected


# --- D-15: classify what is displayed --------------------------------------------------------


@pytest.mark.parametrize(
    ("kwargs", "expected_value", "expected_level"),
    [
        ({"wind": 34.95}, 35.0, H),  # would be Moderate unrounded; UI shows "35.0 mph"
        ({"wind": 34.94}, 34.9, M),
        ({"rain": 0.095}, 0.10, M),  # UI shows "0.10 in/hr"
        ({"rain": 1.004}, 1.00, S),  # UI shows "1.00"; No Travel needs > 1.00
        ({"rain": 1.005}, 1.01, N),
        ({"snow": 3.004}, 3.00, S),
    ],
)
def test_classifies_rounded_value(
    kwargs: dict[str, float], expected_value: float, expected_level: RiskLevel
) -> None:
    full = {"wind": 0.0, "rain": 0.0, "snow": 0.0} | kwargs
    result = assess(
        wind_mph=full["wind"], rain_in_hr=full["rain"], snow_in_hr=full["snow"], load_lb=LIGHT_LOAD
    )
    factor = next(f for f in result.factors if f.condition.value == next(iter(kwargs)))
    assert factor.value == expected_value
    assert result.level == expected_level


def test_round_half_up_is_not_bankers_rounding() -> None:
    assert round_half_up(0.125, 2) == 0.13
    assert round_half_up(0.135, 2) == 0.14
    assert round_half_up(34.95, 1) == 35.0
    assert round_half_up(2.5, 0) == 3.0


# --- §5.3 load rules -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mph", "load", "expected", "rule"),
    [
        # ≥55 mph → No Travel for any load (already No Travel by threshold).
        (55.0, 0, N, Rule.THRESHOLD),
        (60.0, 80_000, N, Rule.THRESHOLD),
        # 45–54 mph + >30,000 lb → No Travel. Exactly 30,000 stays Severe.
        (45.0, 30_000, S, Rule.THRESHOLD),
        (45.0, 30_001, N, Rule.LOAD_WIND_45_54_OVER_30000_LB),
        (54.9, 30_001, N, Rule.LOAD_WIND_45_54_OVER_30000_LB),
        (44.9, 30_001, H, Rule.THRESHOLD),  # below 45 mph the 30k rule does not apply
        # 35–44 mph + >40,000 lb → Severe. Exactly 40,000 stays High.
        (35.0, 40_000, H, Rule.THRESHOLD),
        (35.0, 40_001, S, Rule.LOAD_WIND_35_44_OVER_40000_LB),
        (44.9, 40_001, S, Rule.LOAD_WIND_35_44_OVER_40000_LB),
        (34.9, 45_000, M, Rule.THRESHOLD),  # below 35 mph no load rule applies
        # A load over 40,000 lb is also over 30,000 lb: at 45–54 mph it is No Travel.
        (50.0, 45_000, N, Rule.LOAD_WIND_45_54_OVER_30000_LB),
    ],
)
def test_load_rules(mph: float, load: float, expected: RiskLevel, rule: Rule) -> None:
    assert classify_wind(mph, load) == (expected, rule)
    assert level_for(wind=mph, load=load) == expected


def test_load_rules_use_rounded_wind() -> None:
    # 44.96 mph displays as 45.0 mph, so the 45–54 mph rule must apply.
    assert level_for(wind=44.96, load=30_001) == N


def test_load_rules_do_not_affect_rain_or_snow() -> None:
    assert level_for(rain=0.3, load=80_000) == H
    assert level_for(snow=0.6, load=80_000) == M


# --- §5.4 worst condition wins ---------------------------------------------------------------


def test_checkpoint_takes_worst_condition_and_explains_it() -> None:
    result = assess(wind_mph=30, rain_in_hr=0.6, snow_in_hr=0.0, load_lb=LIGHT_LOAD)
    assert result.level == S
    assert result.dominant == Condition.RAIN
    assert [f.condition for f in result.factors] == [Condition.WIND, Condition.RAIN, Condition.SNOW]
    assert [f.level for f in result.factors] == [M, S, L]


def test_ties_report_the_first_condition() -> None:
    result = assess(wind_mph=36, rain_in_hr=0.3, snow_in_hr=1.5, load_lb=LIGHT_LOAD)
    assert result.level == H
    assert result.dominant == Condition.WIND


def test_all_low() -> None:
    result = assess(wind_mph=5, rain_in_hr=0, snow_in_hr=0, load_lb=LIGHT_LOAD)
    assert result.level == L


@pytest.mark.parametrize(
    "kwargs",
    [
        {"wind_mph": -1},
        {"rain_in_hr": math.nan},
        {"snow_in_hr": math.inf},
        {"load_lb": -5},
    ],
)
def test_rejects_invalid_inputs(kwargs: dict[str, float]) -> None:
    args = {"wind_mph": 0.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0, "load_lb": 0.0} | kwargs
    with pytest.raises(ValueError, match="must be"):
        assess(**args)


def test_worst() -> None:
    assert worst([L, H, M]) == H
    assert worst([]) == L


def test_level_labels() -> None:
    assert [lvl.label for lvl in RiskLevel] == ["Low", "Moderate", "High", "Severe", "No Travel"]


# --- §5.5 continuous index -------------------------------------------------------------------


def _index(*, wind: float = 0, rain: float = 0, snow: float = 0, load: float = LIGHT_LOAD) -> float:
    return risk_index(wind_mph=wind, rain_in_hr=rain, snow_in_hr=snow, load_lb=load)


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({"wind": 0}, 0.0),
        ({"wind": 12.5}, 0.5),
        ({"wind": 25}, 1.0),
        ({"wind": 30}, 1.5),
        ({"wind": 55}, 4.0),
        ({"wind": 90}, 4.0),
        ({"rain": 0.40}, 2.6),
        ({"snow": 2.5}, 3.5),
    ],
)
def test_index_is_piecewise_linear(kwargs: dict[str, float], expected: float) -> None:
    assert _index(**kwargs) == pytest.approx(expected)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"wind": 47, "load": 35_000},  # load rule: No Travel while raw index is ~3.2
        {"wind": 40, "load": 45_000},  # load rule: Severe while raw index is 2.5
        {"rain": 1.00},  # Severe while the raw index reaches 4.0 at the band edge
        {"snow": 3.00},
        {"wind": 54.99},
        {"wind": 20, "rain": 0.3, "snow": 1.2},
    ],
)
def test_index_floor_always_matches_level(kwargs: dict[str, float]) -> None:
    level = level_for(**kwargs)
    index = _index(**kwargs)
    assert math.floor(index) == level
    assert 0 <= index <= 4
