# D-21: Animate the heatmap by cross-fading hourly layers

**Status:** Accepted · **Design doc:** §12.3 Map performance techniques

## Context

Playing 48 hours must stay smooth. Changing a data-driven `heatmap-weight` makes MapLibre lay the
data out again in its worker on every slider move, a frame late at best.

## Decision

Add **one heatmap layer per forecast hour** (49 layers of at most 200 points) and cross-fade the two
hours around the slider time with `heatmap-opacity`, a uniform applied in the same frame.

## Consequences

- Scrubbing and playback redraw within a frame; layers are laid out once and hidden ones cost
  nothing.
- Past 48 h (on longer trips) the heatmap hides rather than freezing on its last hour.
