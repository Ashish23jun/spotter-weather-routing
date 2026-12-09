# D-11: Worldwide trips (revised; was contiguous US only)

**Status:** Accepted, revised · **Design doc:** §6.3 Hours of Service model, §13 Validation and edge cases

## Context

The brief sets no area. The first version limited trips to the contiguous US because the rest rules
and units were American. In review that read as an arbitrary wall for any user outside it, and every
provider is worldwide.

## Decision

Accept trips anywhere. Rest rules follow the region where the trip starts: US (FMCSA, also used
across North America), EU (Regulation (EC) 561/2006 and AETR across Europe), and elsewhere the US
rules with a `RULES_ASSUMED` warning. The legal gross weight is checked only where it is modeled
(US, EU); elsewhere a heavy truck gets `WEIGHT_LIMIT_UNKNOWN` instead of a borrowed limit. The
brief's risk thresholds stay as written, and the display can be metric (D-23).

## Consequences

- Trips in Europe and India work end to end, including place search near the user and a map in one
  language.
- Regions are coarse latitude/longitude boxes; they only need to tell continents apart.
- Country rules beyond the US and EU are a non-goal and are flagged on the plan.
