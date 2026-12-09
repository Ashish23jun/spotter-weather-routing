# D-17: Trips over 930 mi use OSRM, flagged as not truck-aware

**Status:** Accepted · **Design doc:** §7.2 Reliability, §9 External providers

## Context

The public Valhalla server rejects trips whose straight-line span is over 1,500 km (932 mi, error
154).

## Decision

Send trips over **930 mi** in a straight line to OSRM directly, with a `NO_TRUCK_PROFILE` warning
and `truck_aware: false`.

## Consequences

- Long trips still plan, and the plan says the roads were not checked for trucks.
- A self-hosted Valhalla removes the cap through `VALHALLA_URL`.
