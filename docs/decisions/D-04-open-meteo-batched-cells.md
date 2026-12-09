# D-4: Open-Meteo for weather, batched and snapped to 0.05° cells

**Status:** Accepted · **Design doc:** FR-4, §6.4 Sampling the forecast at the ETA, §7.3 Caching

## Context

Every checkpoint needs the hourly forecast at the time the truck gets there, and the heatmap needs
49 hours for up to 200 grid nodes. That is hundreds of locations per plan.

## Decision

Use **Open-Meteo**: hourly wind, rain, showers and snowfall, no key, many locations per request.
Positions are snapped to **0.05° cells** (about 5 km) and cached for 30 minutes, so nearby
checkpoints and repeat plans share forecasts.

## Consequences

- The free tier counts every location as a call (600 a minute), which led to the weather budget
  (D-18).
- A commercial key (`OPEN_METEO_API_KEY`) lifts the limits without code changes.
