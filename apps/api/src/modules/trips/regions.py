"""Driving rules by region (design doc §6.3, D-11).

The brief's risk rules are the same everywhere; what changes with the region is how long a
driver may drive before a break or rest, and the usual legal gross weight. The region is taken
from the trip's origin, where the driver starts and whose rules a carrier plans by.

* **US** (FMCSA, also used for Canada and Mexico): 11 h driving, a 30 min break after 8 h,
  10 h off duty. Gross weight 80,000 lb.
* **EU** (Regulation (EC) 561/2006, and the matching AETR rules across the rest of Europe):
  9 h driving a day, a 45 min break after 4.5 h, 11 h daily rest. Gross weight 40 t.
* **Elsewhere:** no common standard, so the US rest rules are applied and the plan says so.
  There is no weight limit to check against: limits outside these regions vary (often by axle
  count), so the plan only notes a heavy truck and leaves the limit to the carrier.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from modules.shared.geo import LatLon
from modules.trips.eta import HOUR, HosPolicy

LB_PER_KG = 2.20462
US_LEGAL_GROSS_LB = 80_000.0


class RulesRegion(StrEnum):
    US = "US"
    EU = "EU"


@dataclass(frozen=True, slots=True)
class DrivingRules:
    region: RulesRegion
    hos: HosPolicy
    legal_gross_lb: float | None  # None where we don't model a limit
    weight_limit_label: str | None
    assumed: bool  # the trip starts outside every region whose rules we model


US_RULES = DrivingRules(
    RulesRegion.US,
    HosPolicy(max_driving_s=11 * HOUR, break_after_s=8 * HOUR, break_s=0.5 * HOUR,
              rest_s=10 * HOUR),
    legal_gross_lb=US_LEGAL_GROSS_LB,
    weight_limit_label="the 80,000 lb US federal limit",
    assumed=False,
)  # fmt: skip

EU_RULES = DrivingRules(
    RulesRegion.EU,
    HosPolicy(max_driving_s=9 * HOUR, break_after_s=4.5 * HOUR, break_s=0.75 * HOUR,
              rest_s=11 * HOUR),
    legal_gross_lb=round(40_000 * LB_PER_KG),
    weight_limit_label="the usual 40 t (88,185 lb) European limit",
    assumed=False,
)  # fmt: skip

# Coarse boxes are enough: a trip is classified by where it starts, and the boxes only need
# to tell continents apart. Europe reaches the Urals and Turkey (AETR); North America runs
# from Panama to the Arctic and takes in Hawaii and the Caribbean.
_EUROPE = (34.0, 72.0, -25.0, 60.0)  # min lat, max lat, min lon, max lon
_NORTH_AMERICA = (7.0, 84.0, -170.0, -50.0)


def _inside(point: LatLon, box: tuple[float, float, float, float]) -> bool:
    min_lat, max_lat, min_lon, max_lon = box
    return min_lat <= point.lat <= max_lat and min_lon <= point.lon <= max_lon


def rules_for(origin: LatLon) -> DrivingRules:
    if _inside(origin, _EUROPE):
        return EU_RULES
    if _inside(origin, _NORTH_AMERICA):
        return US_RULES
    return DrivingRules(
        US_RULES.region, US_RULES.hos, legal_gross_lb=None, weight_limit_label=None, assumed=True
    )  # fmt: skip
