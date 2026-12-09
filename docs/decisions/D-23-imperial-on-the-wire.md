# D-23: Imperial units on the wire; metric is display only

**Status:** Accepted · **Design doc:** §10 API contract, §12.6 Visual language

## Context

The brief's rules are in mph, in/hr and lb. Users outside the US expect km, km/h, mm and kg.

## Decision

The API speaks **imperial** only. The app converts at the edge, for display and for input, with a
mi·lb / km·kg switch that defaults from the browser's locale. Text the API writes about weight also
carries the numbers, so the app can show it in the chosen units.

## Consequences

- Every threshold is checked in the unit the brief states it in; there is one source of truth.
- Switching units never triggers a request.
