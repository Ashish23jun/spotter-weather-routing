# D-22: Trip places live in a shared draft

**Status:** Accepted · **Design doc:** §12.2 State, FR-1

## Context

Places can be set four ways, as in ride-hailing apps: by search, by current location, by a tap on
the map, or by dragging a pin. The form and the map each show them.

## Decision

Keep origin and destination in a **TripDraftProvider** that both the form and the map read and edit.
Neither owns them.

## Consequences

- All four inputs agree at all times, before and after planning.
- Dragging a pin after a plan updates the form, ready to plan again.
