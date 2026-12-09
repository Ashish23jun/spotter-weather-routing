# D-3: Valhalla truck routing, with OSRM as fallback

**Status:** Accepted · **Design doc:** §6.6 Guaranteeing 3 routes, §7.2 Reliability, §9 External providers

## Context

Routes must suit a truck: weight limits and truck-restricted roads matter, and the brief asks for
three options. Commercial truck routers (HERE, PTV, Trimble) need keys and contracts.

## Decision

Use the public **Valhalla** server's `truck` profile, sending the gross weight, and ask it for two
alternates. When Valhalla fails, refuses, or the trip is too long for the public server, use
**OSRM** (car network). The response says which router was used (`provider`, `truck_aware`).

## Consequences

- Routes respect truck restrictions whenever Valhalla answers; a car route is labelled as such,
  never passed off as a truck route.
- Both are public demo servers with fair-use limits, so routes are cached for an hour and at most
  two run in parallel.
- Routing sits behind a `RoutingProvider` interface; a self-hosted Valhalla is one env var
  (`VALHALLA_URL`).
