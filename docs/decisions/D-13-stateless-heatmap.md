# D-13: Stateless heatmap endpoint

**Status:** Accepted · **Design doc:** §10.3 POST /api/v1/heatmap, §6.7 Heatmap grid

## Context

The heatmap is fetched after the plan, only when the user opens it. The server could keep each
plan's grid in memory, but with several workers the next request may land on another one.

## Decision

The plan returns the grid nodes; the client sends them back to `POST /api/v1/heatmap` with the
departure and load. The server validates and bounds them (at most `HEATMAP_MAX_NODES`, on the global
lattice).

## Consequences

- No shared server state between workers or across restarts.
- A forged request can cost at most one bounded heatmap, within the per-IP rate limit.
