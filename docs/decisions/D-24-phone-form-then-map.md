# D-24: Phones: a form screen, then a map with a pull-up sheet

**Status:** Accepted · **Design doc:** §12.1 Component tree, §7.4 Usability and accessibility

## Context

On a phone, a map squeezed above a form leaves both too small to use.

## Decision

Phones show **one task per screen**: the trip form first, then a full-screen map with a bar for the
trip and a pull-up sheet for the verdict, routes and checkpoints. The back button returns to the
form.

## Consequences

- Matches how ride-hailing and maps apps work, so it needs no explaining.
- The results are a swipe or a tap away; the map is never hidden behind the form.
