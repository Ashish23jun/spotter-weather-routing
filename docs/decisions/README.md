# Decision records

One record per decision in the design doc's decision log ([DESIGN.md §22](../DESIGN.md#22-decision-log)):
the context, what was decided, and what follows from it. The design doc stays the source of
truth for the rules themselves; these records explain why.

| ID | Decision | Status |
|---|---|---|
| [D-1](D-01-django-drf-react-vite.md) | Django + DRF and React + Vite | Accepted |
| [D-2](D-02-maplibre-openfreemap.md) | MapLibre GL with OpenFreeMap styles | Accepted |
| [D-3](D-03-valhalla-with-osrm-fallback.md) | Valhalla truck routing, with OSRM as fallback | Accepted |
| [D-4](D-04-open-meteo-batched-cells.md) | Open-Meteo for weather, batched and snapped to 0.05° cells | Accepted |
| [D-5](D-05-classify-sustained-wind.md) | Classify sustained wind; show gusts | Accepted |
| [D-6](D-06-no-travel-miles-first.md) | Rank by No Travel miles first | Accepted |
| [D-7](D-07-compare-at-displayed-precision.md) | Compare average risk at the displayed precision | Accepted |
| [D-8](D-08-fail-on-missing-weather.md) | Fail the plan if any checkpoint lacks weather | Accepted |
| [D-9](D-09-hos-aware-etas.md) | ETAs include Hours of Service rest | Accepted (extended by D-11) |
| [D-10](D-10-slider-starts-at-departure.md) | Slider hour 0 is the departure, with a moving truck | Accepted |
| [D-11](D-11-worldwide.md) | Worldwide trips (revised; was contiguous US only) | Accepted, revised |
| [D-12](D-12-no-database.md) | No database, no Celery, no authentication | Accepted |
| [D-13](D-13-stateless-heatmap.md) | Stateless heatmap endpoint | Accepted |
| [D-14](D-14-lower-bound-inclusive.md) | Thresholds include their lower bound | Accepted |
| [D-15](D-15-classify-after-rounding.md) | Classify values after rounding to the displayed precision | Accepted |
| [D-16](D-16-load-rules-as-written.md) | Apply the load rules as written | Accepted |
| [D-17](D-17-long-trips-use-osrm.md) | Trips over 930 mi use OSRM, flagged as not truck-aware | Accepted |
| [D-18](D-18-refuse-over-weather-budget.md) | Refuse plans over the weather budget | Accepted |
| [D-19](D-19-geocoding-fallback-breaker.md) | Geocoding falls back to Geoapify, then Open-Meteo, with circuit breakers | Accepted, revised |
| [D-20](D-20-429-fails-fast.md) | A 429 fails fast | Accepted |
| [D-21](D-21-heatmap-crossfade-layers.md) | Animate the heatmap by cross-fading hourly layers | Accepted |
| [D-22](D-22-shared-trip-draft.md) | Trip places live in a shared draft | Accepted |
| [D-23](D-23-imperial-on-the-wire.md) | Imperial units on the wire; metric is display only | Accepted |
| [D-24](D-24-phone-form-then-map.md) | Phones: a form screen, then a map with a pull-up sheet | Accepted |
