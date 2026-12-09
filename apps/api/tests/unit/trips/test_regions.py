"""Which driving rules a trip follows, from where it starts (design doc §6.3, D-11)."""

from __future__ import annotations

import pytest

from modules.shared.geo import LatLon
from modules.trips.eta import HOUR, elapsed_seconds, hos_stops
from modules.trips.regions import EU_RULES, US_RULES, RulesRegion, rules_for


@pytest.mark.parametrize(
    ("lat", "lon", "region", "assumed"),
    [
        (41.88, -87.63, RulesRegion.US, False),  # Chicago
        (43.65, -79.38, RulesRegion.US, False),  # Toronto
        (19.43, -99.13, RulesRegion.US, False),  # Mexico City
        (61.22, -149.9, RulesRegion.US, False),  # Anchorage
        (51.51, -0.13, RulesRegion.EU, False),  # London
        (52.52, 13.40, RulesRegion.EU, False),  # Berlin
        (41.01, 28.98, RulesRegion.EU, False),  # Istanbul (AETR)
        (64.15, -21.94, RulesRegion.EU, False),  # Reykjavik
        (18.52, 73.86, RulesRegion.US, True),  # Pune
        (-33.87, 151.21, RulesRegion.US, True),  # Sydney
        (-23.55, -46.63, RulesRegion.US, True),  # São Paulo
    ],
)
def test_rules_follow_the_origin(
    lat: float, lon: float, region: RulesRegion, assumed: bool
) -> None:
    rules = rules_for(LatLon(lat, lon))
    assert (rules.region, rules.assumed) == (region, assumed)
    # Only the rest rules are borrowed: no weight limit is claimed where none is modeled.
    assert (rules.legal_gross_lb is None) == assumed


def test_eu_rules_break_after_four_and_a_half_hours() -> None:
    stops = hos_stops(13 * HOUR, EU_RULES.hos)
    # Day two's break would come at 13.5 h of driving, after this trip has arrived.
    assert [(s.type.value, s.drive_s / HOUR, (s.end_s - s.start_s) / HOUR) for s in stops] == [
        ("break", 4.5, 0.75),
        ("rest", 9.0, 11.0),
    ]
    # 13 h of driving: 9 h day one (+45 min break, +11 h rest), then 4 h on day two.
    assert elapsed_seconds(13 * HOUR, EU_RULES.hos) == (9 + 0.75 + 11 + 4) * HOUR


def test_us_rules_are_the_fmcsa_ones() -> None:
    assert US_RULES.hos.max_driving_s == 11 * HOUR
    assert US_RULES.hos.break_after_s == 8 * HOUR
    assert US_RULES.legal_gross_lb == 80_000
    assert round(EU_RULES.legal_gross_lb) == 88_185
