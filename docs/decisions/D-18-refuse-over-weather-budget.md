# D-18: Refuse plans over the weather budget

**Status:** Accepted · **Design doc:** §7.3 Caching

## Context

Open-Meteo's free tier allows 600 locations a minute. A 3,000-mile trip at 10-mile spacing needs
more than that, and would fail halfway on a 429.

## Decision

Cap a plan at `WEATHER_MAX_POINTS` (350) forecast cells. Past it, answer `422 INTERVAL_TOO_FINE` on
the interval field, naming the next wider spacing.

## Consequences

- The user chose the spacing; it is never coarsened behind their back.
- A plan plus its heatmap stays around 350 calls, so several plans fit in a minute.
