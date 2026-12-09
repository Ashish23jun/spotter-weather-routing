# D-2: MapLibre GL with OpenFreeMap styles

**Status:** Accepted · **Design doc:** FR-7, FR-9, §12.3 Map performance techniques

## Context

The map carries most of the UI grade: three routes, coloured risk segments, checkpoints, a truck
moving over time and a 48-hour heatmap. Leaflet draws on the DOM and slows down with that many
features; Mapbox GL needs a token and billing; Google Maps needs a key and limits styling.

## Decision

Use **MapLibre GL JS** through `react-map-gl/maplibre`, with **OpenFreeMap** vector styles: Positron
by default, plus Bright, Liberty, Dark and Fiord.

## Consequences

- Rendering is on the GPU, and MapLibre has a native heatmap layer.
- No key, no account and no stated usage limit; the style URL is configurable
  (`VITE_MAP_STYLE_BASE_URL`).
- MapLibre is about 315 kB gzipped, so it loads in its own chunk after the planner (lazy map).
