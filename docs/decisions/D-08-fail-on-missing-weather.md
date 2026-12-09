# D-8: Fail the plan if any checkpoint lacks weather

**Status:** Accepted · **Design doc:** §7.2 Reliability

## Context

A forecast request can fail for some locations. Skipping them would leave gaps, and a gap scores as
Low risk.

## Decision

If any checkpoint has no forecast, the plan fails with `502 UPSTREAM_UNAVAILABLE`. The heatmap is
different: it is optional, and when it fails the routes still show with a retry button.

## Consequences

- The app never calls a route safe on partial data.
- A provider outage stops planning instead of degrading it silently.
