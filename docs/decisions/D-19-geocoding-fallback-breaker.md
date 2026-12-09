# D-19: Geocoding falls back to Open-Meteo, with a circuit breaker on Photon

**Status:** Accepted · **Design doc:** §7.2 Reliability, §9 External providers

## Context

Photon, the primary geocoder, was unreachable for stretches during development. With autocomplete,
every keystroke would wait for its timeout.

## Decision

Fall back to **Open-Meteo geocoding** (cities and towns). After a Photon failure, skip it for 5
minutes (circuit breaker); the fallback never trips the breaker.

## Consequences

- A dead primary costs one 2.5 s timeout per 5 minutes instead of one per keystroke.
- While Photon is down, street addresses are not found; places and towns still are.
