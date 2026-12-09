# D-10: Slider hour 0 is the departure, with a moving truck

**Status:** Accepted · **Design doc:** FR-8, §12.2 State

## Context

The brief asks for a heatmap with a 0–48 h slider. Hour 0 could be "now" or the trip's departure.

## Decision

Hour 0 is the **departure**. A truck marker shows where the selected route's truck is at the slider
time, and the slider runs to the truck's arrival when that is later than 48 h.

## Consequences

- The heatmap and the truck share one timeline: the weather under the truck is the weather it will
  meet.
- A departure later this week shows that week's forecast, not today's.
