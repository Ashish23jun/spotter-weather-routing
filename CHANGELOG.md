# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Security

- Bumped djangorestframework 3.16.1 → 3.18.3 (PYSEC-2026-3827/3828, CVE-2026-114136/7/8).

### Added

- M5 heatmap and timeline:
  - Corridor heatmap of the hourly risk index around all routes, in the risk colours, drawn
    under the routes and loaded only when switched on (with loading, error and retry states)
  - 0–48 h timeline under the map: 15-minute slider, play/pause (48 h in 24 s), the time and
    time since departure, and where the selected route's truck is
  - Truck marker that follows driving time: it stands still through breaks and rests and
    waits at the destination
  - The slider makes no network requests: one heatmap layer per hour, cross-faded by opacity,
    so each step redraws in the same frame (0.5 ms of main-thread work per step)
  - Tests for the cross-fade, the kernel calibration, the heatmap expressions (compiled with
    MapLibre's style-spec), the truck clock and the timeline (87 web tests in all)
- Miles never wrap away from their unit ("773 mi" uses a no-break space).
- M4 map:
  - All routes drawn on one map: the selected route coloured by risk segment with risk-coloured
    checkpoints, the others in grey; white casing so overlays read on all five base styles
  - Route letter labels (buttons) placed on each route's own stretch and kept apart; HOS stop
    pills; origin and destination pins; a risk legend
  - Checkpoint tooltip on hover and popup on click (ETA, risk with the rule behind it, weather)
  - Selection shared by the panel and the map: a card, a route letter or a route line selects
    the route everywhere, and the selected card scrolls into view; a table mile opens that
    checkpoint's popup on the map, and a checkpoint clicked on the map highlights its row
  - Fits each new plan in view; style switches keep overlays and the camera, with no refetch
  - Tests for the GeoJSON builders, label placement, the risk colour expression (run through
    MapLibre's style-spec) and checkpoint focus (56 web tests in all)
- M3 planner UI:
  - Trip form with place autocomplete (WAI-ARIA combobox, debounced, keyboard picking),
    departure, load, checkpoint spacing and rest-break toggle; the API's rules checked before
    sending, and server errors shown on the field they are about
  - Recommendation banner per verdict, API warnings, route cards as a radio group (distance,
    driving and total time, arrival, stacked miles-by-risk bar, worst checkpoint explained)
  - Checkpoint table for the selected route with HOS stops in driving order and the rule
    behind each risk level ("Wind 38.0 mph with a 42,000 lb load → Severe (load rule)")
  - Latest request wins (stale plans aborted), identical requests deduplicated, retry only for
    transient errors; stacked layout on phones
  - 36 new web tests (40 in all)
- Geocoding fallback drops alternate-name matches ("Chicago" no longer suggests "Willard, OH").
- M2 providers and endpoints:
  - `GET /api/v1/geocode`, `POST /api/v1/plan`, `POST /api/v1/heatmap`, with typed request,
    response and error schemas in the generated client (`PlanResponse`, `Route`, `ApiErrorBody`…)
  - Routing: Valhalla truck profile with alternates; OSRM for trips beyond the public Valhalla
    server's 932 mi cap (`NO_TRUCK_PROFILE`) and on failure (`PROVIDER_FALLBACK`); via-waypoint
    top-up to three distinct routes
  - Weather: Open-Meteo batched by 0.05° cell and 6-hour window, cached 30 min; a per-plan
    weather budget (`INTERVAL_TOO_FINE`) that keeps requests under the free tier's 600/min
  - Geocoding: Photon with an Open-Meteo geocoding fallback and a 5-minute circuit breaker
  - One HTTP client for all providers: timeouts, retries with jitter, and 429s that fail fast as
    `503 UPSTREAM_RATE_LIMITED` with `Retry-After`
  - Gzip for API responses
  - 84 new tests (322 in all, 97% coverage): end-to-end API tests for every documented error
    code, with upstream failures covered at the HTTP-client and service level
- M1 domain layer (pure functions, 99% test coverage):
  - `risk.rules`: thresholds, load rules, rounding-before-classification, continuous heatmap index
  - `risk.recommend`: route metrics, six-criterion ranking with No Travel as rule 0, reasons, verdicts
  - `trips.eta`: Hours-of-Service elapsed time and stops, truck speed cap
  - `trips.checkpoints`: N-mile sampling with coverage that sums to the route length
  - `trips.heatmap`: adaptive global-lattice corridor grid and node validation
  - `weather.sampling`: forecast at an ETA (interpolated wind, hourly precipitation buckets)
  - `shared.geo`: haversine, interpolation, polyline decoding, Douglas–Peucker
- M0 foundation: uv + pnpm monorepo, Django API (health check, OpenAPI schema, error envelope,
  request logging), React + Vite web shell with a MapLibre map and OpenFreeMap style switcher,
  generated TypeScript API client, Makefile, pre-commit hooks and CI.
- Requirements and design document (`docs/DESIGN.md`).
