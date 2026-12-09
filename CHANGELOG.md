# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Security

- Bumped djangorestframework 3.16.1 → 3.18.3 (PYSEC-2026-3827/3828, CVE-2026-114136/7/8).

### Fixed

- A plan spent about 3 s of its own work on Render's free tier (a tenth of a CPU), even with
  routes and weather cached: mostly simplifying routes of ~10,000 points. Simplification and
  segment lengths now run without calls in their inner loops, cached points read back twice as
  fast, and each route's processed geometry is reused when a trip is planned again. Results are
  identical; the work dropped from about 150 ms to 40–80 ms on a laptop.
- Place search took about 3.5 s every few minutes while Photon was down: each time its circuit
  breaker reopened, a search waited out Photon's 2.5 s timeout before Geoapify answered. With a
  Geoapify key, Geoapify is now asked first (about 1 s), and Photon only if it fails.
- A few seconds of 503s from Open-Meteo failed the whole plan ("A data service is unavailable"),
  because its retries were only 0.3 s and 0.6 s apart. Weather requests now retry three times,
  about 1, 2 and 4 s apart, before giving up.
- Searching for a street ("MG Road") found nothing while Photon, the main place search, was
  down: the fallback knows only cities and towns, and the input said "No matches". Geoapify
  (optional free key, `GEOAPIFY_API_KEY`) now searches streets and addresses when Photon fails,
  and when no street search can answer, the input says so and suggests the city or the map.
- The overweight warning on a trip outside the US and Europe (India, for one) applied the
  80,000 lb US federal limit, and it was in pounds even with km/kg on screen. Such trips no
  longer get a weight warning (the brief sets no weight limit, and the local one isn't
  modeled). US and EU warnings carry their numbers and show in the units on screen
  ("38,555 kg").
- Map labels changed script at every border (place names in English and the local script
  together, as in "Damascus دمشق"). The map now shows every name in the browser's language,
  falling back to English, on all five styles.
- Route names ("via …") came from local road names, so a trip through Iran or Afghanistan read
  "via جاده هرات-قندهار". They now use the Latin-script part of a road's name or its number
  ("via NH0102", "via Road 44 / Road 2").
- The timeline stopped at +48 h even when the trip was longer, leaving the truck mid-route as
  the slider ended. It now runs to the selected truck's arrival (at least 48 h), with ticks
  spaced to fit; the heatmap, which covers 48 h, hides past them and the readout says so.
- On trips shorter than 48 h the truck arrived while the bar still looked unfinished. The bar
  now shows the trip: teal up to an "Arrive" mark, dashed after it where only the forecast
  goes on. Play stops at the arrival and continues through the forecast when pressed again.

### Added

- Production image (`infra/docker/Dockerfile`): Node builds the web app, Gunicorn runs Django
  as a non-root user and WhiteNoise serves the pre-compressed build. `make docker` runs it
  locally.
- Render blueprint (`render.yaml`): one free Docker web service with a generated secret key; the
  app trusts the host Render names. The health check answers probes before the host and HTTPS
  checks.
- README rewritten for reviewers: what the app does, how it decides, how to run and deploy it,
  with screenshots. Decision records for D-1 to D-24 (`docs/decisions`) and a Loom walkthrough
  script (`docs/loom-script.md`).
- Phone layout as two screens: the trip form full screen with "Plan routes" pinned at the
  bottom, then the map full screen with a top bar (trip and Edit) and a pull-up sheet holding
  the verdict, route cards and checkpoint list (three heights; drag or tap the handle; Escape
  shrinks it). The map opens only when a plan succeeds; the phone's back button returns to
  the form with everything kept. Plans and picked checkpoints are framed clear of the overlays.
- Worldwide trips, with places set the way ride-hailing apps do it:
  - Place search anywhere in the world, nearest to the user (or the map view) first
  - **My location** fills a field from the browser's location and names it; a "you are here"
    dot on the map. Blocked or unavailable location is explained, and nothing else depends on it.
  - **On map**: tap the map to set the origin or destination (Esc cancels)
  - Draggable origin and destination pins, before and after planning; dragging a planned trip's
    pin plans it again from there
  - `GET /api/v1/reverse-geocode`: Photon, then Nominatim (1 request/s), then the coordinates
- Rest breaks by the rules where the trip starts: US (FMCSA) in North America, EU 561/2006 in
  Europe (9 h driving, 45 min break after 4.5 h, 11 h rest, 40 t gross), and US rules elsewhere
  with a `RULES_ASSUMED` warning. The plan reports `driving_rules`.
- Display units: a mi · lb / km · kg switch in the header, metric by default outside the US,
  Liberia and Myanmar, and remembered. The load can be typed in kilograms; the API stays in
  miles and pounds, and risk explanations keep the rule's own value in brackets.
- Clear answers when no road connects two places (`NO_ROUTE`, for example across a sea), and
  `NO_TRUCK_ROUTE` when a truck-restricted centre blocks the truck router.
- M6 hardening:
  - The map loads after the planner (lazy chunk). If its code fails or it throws, an error
    boundary offers Try again while the planner keeps working.
  - Clear messages when the browser has no WebGL or the base map fails to load (with Try again);
    "Planning routes…" on the map while a plan is fetching
  - Severe and No Safe Route banners offer "Watch the next 48 hours on the map", which switches
    the heatmap on and plays the timeline
  - PageUp/PageDown move the timeline by 3 hours; the risk legend stays visible on phones
  - Static files are pre-compressed with Brotli and gzip (`make build`). Hashed assets are
    cached as immutable; the HTML shell is revalidated on every load.
  - axe-core accessibility checks in the web tests, and performance budgets measured live
    (design doc §7.1). 103 web tests in all.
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

### Changed

- Typography and layout follow one design scale, colours unchanged: Inter (self-hosted, four
  weights), a six-step text scale with 14px as the workhorse and nothing under 12px but the
  timeline ticks, 4px-based spacing, 16/12/8 px radii, 40px inputs with 16px text, 36–40px
  buttons and 32px minimum targets. A lint check keeps text sizes and weights on the scale.
- Trips are no longer limited to the contiguous US (decision D-11 revised in the design doc):
  `OUT_OF_SERVICE_AREA` is gone, and the heatmap accepts any corridor on the map.
- The map opens on the whole world and frames the places as they are set.
- CI actions moved to their Node 24 releases (checkout v7, setup-node v7, setup-uv v10,
  pnpm/action-setup v6).
- The JavaScript budget now covers what the first paint needs (≤ 100 KB Brotli; 76 KB measured)
  instead of MapLibre's own size (design doc §7.1).

### Fixed

- Berlin → Munich failed with `NO_ROUTE`: Valhalla's truck profile refuses points in
  truck-restricted city centres. It now retries with a 1 km snapping radius, then falls back to
  the car network with a warning.
- OSRM "routed" New York from London by snapping New York to a road in Portugal; a point more
  than 5 km from any road now means there is no route.
- React was bundled into the MapLibre chunk, which put the whole map engine on the first paint;
  MapLibre now loads only with the map.
- Hashed assets were never cached as immutable (the rule didn't match Vite's file names).
- Submitting a form with errors now moves focus to the first invalid field on the first try.
- Moderate risk chips met only 3.4:1 contrast; every level is now at least 5.1:1.
- Upstream request logs (ours and httpx's) contained exact coordinates; they're now rounded to 0.1°.
