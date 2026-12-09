# Weather-Aware Truck Routing — Requirements & Design

| | |
|---|---|
| **Status** | Approved for build |
| **Version** | 1.0 (2026-12-08) |
| **Scope** | Spotter Full Stack Developer assessment |
| **Stack** | React (Vite, TypeScript) · Django + DRF · MapLibre GL JS · OpenFreeMap |

---

## Contents

1. [Context](#1-context)
2. [Goals and non-goals](#2-goals-and-non-goals)
3. [Users and user stories](#3-users-and-user-stories)
4. [Functional requirements](#4-functional-requirements)
5. [Business rules (authoritative)](#5-business-rules-authoritative)
6. [Algorithms](#6-algorithms)
7. [Non-functional requirements](#7-non-functional-requirements)
8. [Architecture](#8-architecture)
9. [External providers](#9-external-providers)
10. [API contract](#10-api-contract)
11. [Backend design](#11-backend-design)
12. [Frontend design](#12-frontend-design)
13. [Validation and edge cases](#13-validation-and-edge-cases)
14. [Security](#14-security)
15. [Testing strategy](#15-testing-strategy)
16. [Code quality and tooling](#16-code-quality-and-tooling)
17. [Repository structure](#17-repository-structure)
18. [Deployment](#18-deployment)
19. [Optional: AI trip briefing](#19-optional-ai-trip-briefing)
20. [Delivery plan](#20-delivery-plan)
21. [Risks](#21-risks)
22. [Decision log](#22-decision-log)
23. [Glossary](#23-glossary)

---

## 1. Context

**Spotter AI** is a US freight-technology company. Its products include an AI-powered TMS, the Sentinel hiring and safety platform, the Spotter Driver app and Spotter Lens freight analytics. Its customers are trucking carriers, brokers and drivers. The engineering stack is Django + React.

The assessment asks for a web app that helps a truck driver choose the safest route, weighing **weather, load weight and travel time**.

**How the assessment is scored, and what each part means for us:**

| Weight | Area | What it means for this design |
|---|---|---|
| 40% | Routes, weather, risk and recommendation logic | Rules are deterministic and fully specified, ambiguities are resolved on paper (§5), and every boundary is tested. |
| 40% | UI, map and heatmap smoothness and performance | GPU rendering. The slider never calls the network. Overlays update through paint properties, not by re-adding layers. |
| 15% | Code quality | A pure domain layer, thin HTTP views, typed contracts, lint and type checks, CI. |
| 5% | Documentation and walkthrough | This document, the README, the decision log and a Loom script. |

> The brief says: *"Prioritize correctness and clarity over extra features."* Every feature in this document either is required or makes a required output more correct.

---

## 2. Goals and non-goals

### Goals
- **G1.** Return 3 distinct truck routes and recommend one, with a reason a driver can check.
- **G2.** Base each risk on the forecast **at the time the truck will be at that point**, not the weather right now.
- **G3.** Make the map, checkpoints and the 0–48 h heatmap feel instant and smooth.
- **G4.** Zero setup: no API keys needed to clone, run or host. One optional free key (Geoapify) makes street search faster and keeps it working while Photon is down.
- **G5.** Make the logic easy to audit: every number the user sees can be traced to a written rule.

### Non-goals
- Building a routing engine, or storing map, road or weather data ourselves.
- User accounts, saved trips, or a fleet or dispatch workflow.
- Live traffic, road closures, bridge clearances, hazmat routing.
- Fuel-stop planning and the full HOS rule set (70-hour/8-day cycle, sleeper-berth split). See the simplified HOS model in §6.3.
- Mobile-native apps. The web app is responsive, but it's built for desktop first.
- Country-specific trucking law beyond the US and EU driving-time rules (§6.3, D-11).

---

## 3. Users and user stories

**Primary user:** a truck driver or dispatcher planning a single trip before departure.

| ID | As a… | I want to… | So that… |
|---|---|---|---|
| US-1 | driver | enter origin, destination, departure time and load weight | I get routes for my actual trip |
| US-2 | driver | see 3 route options on a map with distance, time and ETA | I can compare them |
| US-3 | driver | see which route is recommended **and why** | I can trust the recommendation |
| US-4 | driver | see weather and risk at each checkpoint at the time I'll be there | I know where and when trouble is |
| US-5 | driver | scrub through the next 48 hours of weather along the corridor | I can see storms moving relative to my truck |
| US-6 | driver | be told clearly when **no** route is safe | I can delay instead of driving into danger |
| US-7 | driver | choose how often weather is sampled (10, 25 or 50 mi) | I can trade detail for speed |

---

## 4. Functional requirements

Each requirement lists acceptance criteria (**AC**) that we test against.

### FR-1 Trip input
- Fields:
  - origin and destination (with autocomplete)
  - departure date and time (local, defaults to the next half hour)
  - load weight in lb (or kg when the display units are metric; sent in lb)
  - sampling interval of 10, 25 or 50 mi (default 25; shown as 16, 40 or 80 km in metric)
- Places can be anywhere in the world, and are set in four ways, as in a ride-hailing app: typed (suggestions near the user first), **My location** (browser geolocation, then named by reverse geocoding), **On map** (tap a point), or by **dragging** a pin, which plans the trip again from there.
- **AC:** the user can type free text without picking a suggestion; the backend geocodes it. Invalid input shows a message next to the field and is never silently corrected. A blocked or unavailable location explains itself and leaves every other way open.

### FR-2 Three route options
- The routing provider is asked for 3 truck routes (the main route plus 2 alternates).
- If it returns fewer than 3, extra candidates are generated by forcing the route through a waypoint (§6.6).
- **AC:**
  - Each pair of returned routes overlaps by less than 85%.
  - No route takes more than 1.5× as long as the fastest one.
  - If 3 such routes don't exist (for example, a very short trip), the response contains fewer and includes a warning. Duplicates are never shown.

### FR-3 Checkpoints and ETAs
- Checkpoints are placed every *N* miles along each route, plus one at the origin (mile 0) and one at the destination.
- Each checkpoint has an ETA from the truck-speed model, including HOS rest breaks (§6.3).
- **AC:** ETAs increase from one checkpoint to the next. The ETA at the destination equals the route's arrival time.

### FR-4 Weather at the ETA
- Weather at each checkpoint is taken from the hourly forecast at that checkpoint's ETA, using the interpolation rules in §6.4.
- **AC:** each checkpoint shows sustained wind, gusts, rain rate, snow rate, temperature and conditions.

### FR-5 Risk classification
- Risk follows §5 exactly: one level per condition, then the load rules, then the worst condition wins.
- **AC:** every checkpoint shows its level **and the rule that set it** (for example, "Wind 47.0 mph with 35,000 lb load → No Travel (load rule)").

### FR-6 Recommendation
- Routes are ranked with the order in §6.5.
- **AC:**
  - Exactly one route is marked recommended.
  - The reason names the first criterion that separated it from the runner-up.
  - If the recommended route has any No Travel miles, the verdict is `NO_SAFE_ROUTE` and the UI shows a prominent warning.

### FR-7 Map
- The map shows:
  - all routes, with the selected one colored by risk segment
  - route letter labels
  - checkpoints colored by risk, with a popup on click and a tooltip on hover
  - HOS stop markers
  - origin and destination pins
- Route cards show distance, drive time, total time, ETA, miles per risk level (a stacked bar), average risk and the worst checkpoint.
- **AC:** selecting a card highlights the route on the map, and clicking a route on the map selects its card.

### FR-8 Corridor heatmap with a trip-length slider
- A heatmap of the risk index covers a band around all routes.
- The slider runs from departure for **48 hours**, or to the selected truck's arrival (rounded up to the hour) when that is later, in 15-minute steps, with a play/pause button.
- The bar shows the trip on it: teal up to an **Arrive** mark at the truck's arrival, then dashed where only the forecast goes on. Play stops at the arrival; playing again continues through the forecast, and "Watch the next 48 hours" plays straight through. A trip that ends the timeline needs no mark. The heatmap covers the first 48 hours; past them it hides and the readout says "Heatmap ends at +48h", rather than holding its last hour as if it were current.
- A truck marker shows where the selected route's truck is at the slider time.
- **AC:** moving the slider makes **no** network requests and redraws within one frame.

### FR-9 Map styles
- A style switcher offers the five OpenFreeMap styles: **Positron (default)**, Bright, Liberty, Dark and Fiord.
- Every place and road name is shown in **one language**: the browser's language, then English, then a Latin transliteration, then the local name. The styles as published print the Latin and local names together ("Damascus دمشق"), so a trip across borders changed script in every country. The vector tiles carry names in about 80 languages; the app fetches each style once and rewrites its name labels (`lib/mapLabels.ts`). Road-number shields are left as they are.
- **AC:** switching style keeps all overlays and the slider position, and makes no API calls.

---

## 5. Business rules (authoritative)

This section is the single source of truth for risk logic. The code in `modules/risk/rules.py` implements it one-to-one, and every row here has a unit test.

### 5.1 Risk levels

| Level | Name | Score |
|---|---|---|
| 0 | Low | 0 |
| 1 | Moderate | 1 |
| 2 | High | 2 |
| 3 | Severe | 3 |
| 4 | No Travel | 4 |

### 5.2 Condition thresholds

The brief's table overlaps at its boundaries (for example, 0.25 appears in both Moderate and High). We resolve this with **intervals that include their lower bound and exclude their upper bound**, except where the brief says strictly greater (`>`).

| Condition (unit) | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Sustained wind (mph) | w < 25 | 25 ≤ w < 35 | 35 ≤ w < 45 | 45 ≤ w < 55 | **w ≥ 55** |
| Rain rate (in/hr) | r < 0.10 | 0.10 ≤ r < 0.25 | 0.25 ≤ r < 0.50 | 0.50 ≤ r ≤ 1.00 | **r > 1.00** |
| Snow rate (in/hr) | s < 0.5 | 0.5 ≤ s < 1.0 | 1.0 ≤ s < 2.0 | 2.0 ≤ s ≤ 3.0 | **s > 3.0** |

**Classify what is displayed.** Values are rounded to the precision shown in the UI *before* classification:
- wind to 0.1 mph
- rain and snow to 0.01 in/hr

This rules out a UI that shows "35.0 mph" next to a Moderate label.

**Definitions:**
- *Rain rate* = `rain + showers` from Open-Meteo, in inches over the hour.
- *Snow rate* = `snowfall` in inches over the hour.
- *Wind* = sustained 10 m wind speed. Gusts are displayed but not classified (D-5).

### 5.3 Load rules

`L` = load weight in lb (the cargo, not the gross vehicle weight). These rules apply to the **wind** level only, after the thresholds in §5.2:

| Wind | Load | Wind level becomes |
|---|---|---|
| w ≥ 55 | any | No Travel |
| 45 ≤ w < 55 | L > 30,000 | No Travel |
| 35 ≤ w < 45 | L > 40,000 | Severe |
| otherwise | — | unchanged from §5.2 |

Boundaries are strict as written: **exactly** 30,000 lb in 45–54 mph wind stays Severe, and **exactly** 40,000 lb in 35–44 mph wind stays High.

> **Domain note for the README.** In real crosswinds, *empty or light* trailers are the most likely to blow over. The brief's rules raise the risk for *heavy* loads instead. We implement the brief exactly as written and flag this point in the docs.

### 5.4 Checkpoint risk

```
checkpoint_level = max(wind_level_after_load_rules, rain_level, snow_level)
```

The response lists each contributing factor and the one that dominated.

### 5.5 Continuous risk index (heatmap only)

The heatmap needs a smooth value, not a five-step one. For each condition we map its value piecewise-linearly through the thresholds. For wind: `0→0, 25→1, 35→2, 45→3, 55→4`; rain and snow work the same way using their own thresholds. Then we clamp the result to the discrete level:

```
index = clamp(max(wind_i, rain_i, snow_i), level, level + 0.99)
```

This guarantees `floor(index) == checkpoint_level`, so the heatmap colors always agree with the discrete classification, including when a load rule overrides the wind level.

---

## 6. Algorithms

### 6.1 Truck speed and driving time

- The routing provider (Valhalla `truck` costing) returns times per maneuver, based on truck speeds. Speed is capped at **65 mph** (Valhalla `top_speed = 105 km/h`).
- Gross weight sent to the router = load + **35,000 lb tare** (a typical tractor with a 53′ trailer), converted to metric tons. Weight-restricted roads are avoided.
- Within each maneuver, time is spread across the route's shape points in proportion to distance. This gives cumulative driving seconds at every vertex.
- The OSRM fallback uses per-segment durations from its annotations, with the same 65 mph cap applied segment by segment.

### 6.2 Checkpoint sampling

1. Compute cumulative miles along the full-resolution route geometry (haversine).
2. Place checkpoints at `0, N, 2N, …` while less than the route length `D`, then add the destination at `D`. If the last regular checkpoint is within 0.1 mi of `D`, the destination replaces it.
3. Each checkpoint's position and driving time are interpolated linearly between the surrounding vertices.
4. **Coverage:** checkpoint *i* covers the miles from halfway back to the previous checkpoint to halfway forward to the next (`[(dᵢ₋₁+dᵢ)/2, (dᵢ+dᵢ₊₁)/2]`, clipped to `[0, D]`). The coverages add up to exactly `D`, so the "miles per risk level" totals always add up to the route length.

### 6.3 Hours of Service (HOS) model

Without rest stops, a 2,000-mile ETA would be off by more than 20 hours, and we would read the wrong forecast. The rules come from **where the trip starts** (`trips/regions.py`; the response's `driving_rules` says which were used):

| Region (by origin) | Driving per shift | Break | Rest | Legal gross weight |
|---|---|---|---|---|
| **US** (FMCSA property carriers; also Canada, Mexico and the rest of North America) | 11 h | 30 min after 8 h | 10 h | 80,000 lb |
| **EU** (Regulation (EC) 561/2006, and the matching AETR rules across the rest of Europe) | 9 h | 45 min after 4.5 h | 11 h | 40 t (88,185 lb) |
| **Elsewhere** | US rules, with a `RULES_ASSUMED` warning | | | Not modeled: limits vary by country and axle count, so none is checked and none is claimed |

The regions are coarse latitude/longitude boxes: they only have to tell continents apart. The brief's risk rules (§5) are the same everywhere.

- The driver starts the trip fresh.
- Not modeled: the 14 h window (it can't bind when the only on-duty time is driving and breaks), the 70 h/8-day cycle (it can't bind because trips are capped at 3,500 mi, about 58 h of driving), and the EU's 10 h days twice a week and reduced rests (we use the standard day, which is never longer than the law allows).

Converting driving seconds `d` to elapsed seconds since departure (US values shown; the EU uses 9 h, 4.5 h, 0.75 h and 11 h):

```
SHIFT = 11h, BREAK_AT = 8h, BREAK = 0.5h, REST = 10h
k = 0 if d == 0 else ceil(d / SHIFT) - 1     # completed shifts before this point
r = d - k * SHIFT                             # driving within the current shift, in (0, SHIFT]
elapsed = k * (SHIFT + BREAK + REST) + r + (BREAK if r > BREAK_AT else 0)
```

- Stops are emitted at the driving-time marks `8h + k·11h` (break) and `11h + k·11h` (rest), each with a location, start and end.
- HOS is on by default. A request flag `apply_hos=false` turns it off for comparison.

### 6.4 Sampling the forecast at the ETA

Open-Meteo returns hourly values in UTC.

- **Wind and gusts** (instantaneous values): linear interpolation between the two hours around the ETA.
- **Rain and snow** (each hourly value is the total for the *preceding* hour): use the bucket that contains the ETA, i.e. the value at `ceil_to_hour(eta)`.
- **Temperature and weather code:** the nearest hour.
- **Cell rounding:** checkpoint coordinates are snapped to a 0.05° grid (about 5 km, close to the resolution of the forecast models). Checkpoints in the same cell share one forecast. This removes duplicates where routes overlap and keeps upstream calls low.

### 6.5 Route recommendation

Routes are sorted by this key, smallest first:

| # | Criterion | Comparison precision |
|---|---|---|
| 0 | No Travel miles *(added, see D-6)* | 0.1 mi |
| 1 | Severe miles | 0.1 mi |
| 2 | High miles | 0.1 mi |
| 3 | Average risk, distance-weighted, 0–4 | 0.01 (the displayed precision) |
| 4 | Total travel time, including HOS | 1 s |
| 5 | Distance, then route id | deterministic tie-break |

- **Average risk** = `Σ(levelᵢ × coverage_milesᵢ) / D`. Weighting by distance stops a route from looking better just because it has more checkpoints.
- **Why compare at displayed precision:** a difference too small to display (for example, 0.512 vs 0.514) must not outweigh hours of travel time. Ties at the displayed precision go on to the next criterion, so the user can check the ranking from the numbers on screen.
- **Reason text:** for the winner against the runner-up, report the first criterion where they differ, for example "Recommended: 0 Severe miles vs 42.5 on Route B."
- **Verdict** for the recommended route:

| Verdict | Condition |
|---|---|
| `NO_SAFE_ROUTE` | No Travel miles > 0 |
| `SEVERE` | Severe miles > 0 |
| `CAUTION` | High miles > 0 |
| `CLEAR` | otherwise |

### 6.6 Guaranteeing 3 routes

1. Ask Valhalla for the main route plus 2 alternates (`alternates: 2`).
2. If fewer than 3 distinct routes come back, generate a via-waypoint candidate:
   - Take the midpoint of the main route, offset it perpendicular to the origin→destination line by ±15%, then ±25%, of the straight-line distance.
   - Snap it to a major road with `search_filter.min_road_class = "primary"`.
   - Route through it (`type: "through"`).
3. Keep a candidate only if it overlaps every kept route by less than 85% and takes no more than 1.5× the fastest time.
   - **Overlap** = the share of 1-mile samples on route A that lie within 0.3 mi of route B, taking the larger of A→B and B→A.
4. Stop after 3 routes or 4 attempts. Run at most 2 requests in parallel, to stay within fair use of the public server.

### 6.7 Heatmap grid

- **Corridor** = all points within `R = max(30 mi, 1.5 × step)` of any route.
- **Lattice:** a global grid with step `s` from `{0.1, 0.2, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0}°`. We choose the smallest step that gives **≤ `HEATMAP_MAX_NODES` (200) nodes**; the cap comes from the weather budget in §7.3. Nodes are never truncated to fit (that would blank part of the corridor); if even 2° is too fine, the request fails. Because nodes sit on a global lattice, a repeated search hits the cache.
- **Hours:** departure rounded down to the hour, then `+0…+48 h` (49 values per node). Each value is the continuous index from §5.5, computed with the request's load.
- **Building the grid:** sample each route every `d = min(R, s miles) / 2` and mark the lattice nodes within `R + d/2` of a sample. Every route point is within `d/2` of a sample, so no node within `R` of the route can be missed (no geometry library needed).

---

## 7. Non-functional requirements

### 7.1 Performance budgets

| Metric | Budget | Measured in M6 |
|---|---|---|
| `POST /api/plan`, 1,000 mi trip, 25 mi interval, cold cache | p50 ≤ 4 s, p95 ≤ 8 s | 3.1 s Minneapolis → Dallas (1,027 mi, Valhalla); 2.3 s Atlanta → Kansas City (839 mi); 4.0 s Nashville → Denver (1,376 mi, OSRM) |
| `POST /api/plan`, warm cache | p50 ≤ 1 s | 0.2 s |
| `POST /api/heatmap`, cold | p50 ≤ 3 s | 0.6–0.7 s (M2, below) |
| Slider move or playback | 0 network requests; ≥ 55 fps on a mid-range laptop | 0 requests; 0.5 ms of main-thread work per step (p95 2.1 ms) |
| Route or style switch | < 100 ms; no refetch | Route 23 ms median (max 42 ms), style 29 ms (max 30 ms); 0 requests |
| `/api/plan` response size | ≤ 400 KB gzipped (geometry simplified, coordinates at 5 decimals) | 37–44 KB |
| Upstream calls per plan (cold) | ≤ 10 | 2–3 (Valhalla trips); 7 (OSRM trips: 5 routing + 2 weather) |
| Frontend JS on the first paint (Brotli) | ≤ 100 KB | 76 KB, plus 3 KB of CSS; first contentful paint 184 ms (local server) |
| Map code, loaded lazily after the first paint (Brotli) | MapLibre plus ≤ 25 KB of ours | 375 KB: MapLibre 244 KB, its worker 122 KB, ours 9 KB |

**The JavaScript budget was revised in M6.** The original budget (≤ 450 KB gzipped, MapLibre included) was set before MapLibre 6 was measured: its main bundle and worker alone are 458 KB gzipped, and that part isn't ours to shrink. So the budget now covers what we control:

- **First paint.** The map is loaded lazily (`React.lazy`), so the planner renders and works while MapLibre arrives.
- **Our own map code.** It stays small; MapLibre is in its own long-cached chunk.

The production build is pre-compressed (`make build` writes `.br` and `.gz` next to each file, served by WhiteNoise). Hashed assets are cached as `immutable`. The HTML shell is `no-cache`, because it names the bundles of the current deploy.

Measured against the live providers during M2 (cold caches, one laptop):

| Trip | Router | `/plan` | `/heatmap` |
|---|---|---|---|
| Dallas → Houston, 240 mi, 10 mi interval | Valhalla | 2.0 s, 3 routes | 144 nodes, 0.6 s |
| Chicago → Denver, 1,003 mi, 25 mi interval | OSRM | 8.1 s, 3 routes (≈ 2.5 s of it was the Photon timeout, §7.2) | 164 nodes, 0.7 s |

The rest is waiting on providers. Our own work on a 1,000-mile plan is about 80 ms on a laptop, or about 40 ms when the trip's routes were planned before; Render's free tier has a tenth of a CPU, which makes that roughly 20 times longer. The heavy part is per-vertex work on routes of about 10,000 points: simplification runs with squared distances and no calls in its inner loop, segment lengths are one inlined pass, points pickle as their constructor call (half the cache read time), and each route's miles, driving time and simplified geometry are kept per worker (`_prepare`, the 9 most recent routes, keyed by the route itself), so re-planning a trip with another departure, interval or rest setting skips them.

### 7.2 Reliability
- Every upstream call has an explicit timeout (routing 15 s, weather 10 s, geocoding 5 s; Photon 2.5 s, Geoapify 3 s). Connection errors and 5xx responses are retried up to 2 times, with exponential backoff and jitter (about 0.3 s, then 0.6 s). **Weather** is retried 3 times, about 1, 2 and 4 s apart: a plan needs every forecast (D-8) and is not per keystroke, and Open-Meteo was seen answering 503 for a few seconds before recovering.
- **429 fails fast.** The free tiers limit per minute, so retrying a few seconds later only burns more quota. A 429 is retried only when `Retry-After` is ≤ 2 s; otherwise the API answers at once with `503 UPSTREAM_RATE_LIMITED` and a `Retry-After` header (D-20).
- **Routing:** the public Valhalla server rejects trips whose straight-line span exceeds 1,500 km (932 mi, error 154). Trips over 930 mi go straight to OSRM with a `NO_TRUCK_PROFILE` warning; if Valhalla fails or still refuses, routing falls back to OSRM with `PROVIDER_FALLBACK`. The response says which provider was used (`provider`, `truck_aware`) (D-17).
- **Truck access near the ends:** Valhalla's truck profile refuses points inside truck-restricted city centres (error 442), though roads exist. It is asked again with a 1 km snapping radius, so the route starts at the nearest truck-legal road; if it still finds none, routing uses OSRM with `NO_TRUCK_ROUTE`.
- **No road between the places:** OSRM snaps each point to the nearest road *in its whole network*, so New York from London "routes" to a road in Portugal. If a point moved more than 5 km to reach a road, there is no route: `NO_ROUTE`, saying the places may be separated by sea or far from any road.
- **Geocoding:** Geoapify (streets, addresses and places, worldwide, from OpenStreetMap) first when `GEOAPIFY_API_KEY` is set; then Photon (the same kinds of places, keyless); then Open-Meteo geocoding (cities and towns only). With a key, a Photon outage costs a search nothing. A failing provider is skipped for 5 minutes (circuit breaker), so a dead one costs one timeout per window instead of one per keystroke; the last never trips. Once one street search has answered, even with nothing, the next street search is skipped (it would only spend Geoapify's 3,000 a day). When no street search could answer, the response says `limited: true` and the input says street search is down instead of "No matches" (D-19).
- **Reverse geocoding** (naming "My location" and map picks): Photon, then Nominatim (at most one request per second, as its policy asks), then the coordinates themselves ("33.8688° S, 151.2093° E"). Naming never blocks: the place is usable at once by its coordinates, and the name replaces them when it arrives.
- If weather is unavailable for any checkpoint, the plan **fails with `502 UPSTREAM_UNAVAILABLE`**. We never show a route as safe on partial data (D-8).
- If the heatmap fails, the routes still display; the map shows a retry button.

### 7.3 Caching

Django's cache framework is used: an in-memory cache by default, or Redis when `REDIS_URL` is set.

| Item | Key | TTL |
|---|---|---|
| Geocode | normalized query + the nearby point rounded to 1° | 24 h |
| Geocode with no results | same | 5 min (a miss may only mean the address-capable primary was down) |
| Reverse geocode | point rounded to 4 decimals (about 11 m) | 24 h; a coordinates-only answer after a provider failure is not cached |
| Routes | rounded origin/destination + gross weight | 1 h |
| Routes from the fallback router | same | 5 min (return to the truck router soon after an outage) |
| Forecast | 0.05° cell + 6 h-aligned time window | 30 min |

**Weather budget.** Open-Meteo's free tier counts **every location** in a request as one call: 600 per minute, 5,000 per hour, 10,000 per day. We confirmed the per-minute limit live (HTTP 429 after about 750 locations in a minute). So:

- A plan may use at most `WEATHER_MAX_POINTS` (350) distinct forecast cells. A 1,000 mi trip at 25 mi spacing needs about 130; at 10 mi spacing, about 330. Past the cap the API returns `422 INTERVAL_TOO_FINE` on `interval_mi`, naming the next wider spacing, rather than failing halfway on a 429 (D-18).
- The heatmap is capped at `HEATMAP_MAX_NODES` (200), so a typical plan plus its heatmap costs about 350 calls.
- The frontend requests the heatmap only when the heatmap layer is opened, and every answer is cached.
- `OPEN_METEO_API_KEY` switches to the commercial tier, which has no such limits.

### 7.4 Usability and accessibility
- Risk is never shown by color alone: every risk color has a text label, and the legend is always visible.
- The form, route cards and slider are fully keyboard-operable, with ARIA labels. The slider supports arrow keys (15 minutes) and PageUp/PageDown (3 hours).
- Times are shown in the user's local time zone with its abbreviation. All data is in UTC internally.
- The palette meets WCAG AA contrast on both Positron and Dark.

### 7.5 Operability
- `GET /api/health` reports app status (it doesn't call upstreams).
- Logs are structured, with a request id, per-upstream timings and cache hit/miss.
- Exact addresses are never logged; only coordinates rounded to 0.1°. Upstream URLs are logged through `core.http.redact`, which rounds every coordinate-like number in the path. httpx's own request log, which prints full URLs, is set to `WARNING`.

---

## 8. Architecture

```
┌──────────────────────── Browser ────────────────────────┐
│ React + Vite + TS                                        │
│  features/planner  ── form, cards, checkpoint table      │
│  features/map      ── MapLibre GL (WebGL)                 │
│        │  ▲ vector tiles (direct)                          │
│        │  └──────────────── OpenFreeMap ◄───────────────┐ │
└────────┼──────────────────────────────────────────────────┘
         │ /api/* (same origin)
┌────────▼──────────── Django + DRF (one container) ───────────┐
│ views (thin) → trips.service (orchestrator)                   │
│                 ├─ geocoding.service ──► Photon, Geoapify     │
│                 │                         └► Open-Meteo geo   │
│                 ├─ routing.service ────► Valhalla (truck)     │
│                 │                         └► OSRM (fallback)  │
│                 ├─ weather.service ────► Open-Meteo (batched) │
│                 └─ pure domain: risk.rules, risk.recommend,   │
│                    trips.eta (HOS), trips.checkpoints,        │
│                    trips.heatmap                              │
│ WhiteNoise serves the built React app                         │
└───────────────────────────────────────────────────────────────┘
```

### Request flow: plan

1. If no coordinates were sent, geocode the origin and destination in parallel.
2. Get routes: Valhalla, with OSRM as fallback, plus via-waypoint candidates if fewer than 3 (§6.6).
3. For each route: compute driving times, apply HOS, sample checkpoints and attach ETAs.
4. Snap checkpoints to forecast cells, remove duplicates, and fetch weather in one batch (in chunks of ≤ 100 locations, 4 in parallel).
5. Sample weather at each ETA, classify each checkpoint, aggregate per route, then rank.
6. Build the response: simplified geometry, per-vertex time offsets, risk segments, checkpoints, stops, metrics, recommendation, and the list of heatmap grid nodes.

### Request flow: heatmap

The frontend sends `POST /api/heatmap` with the grid nodes from the plan response, the departure time and the load. The backend fetches hourly forecasts for those nodes (cached) and returns 49 index values per node.

The endpoint is **stateless**: the client sends the nodes back, so no server-side session or shared cache is required. The server checks that every node lies on the lattice, inside the service bounds, unique, and that there are at most `HEATMAP_MAX_NODES`.

### Technology choices

| Concern | Choice | Alternatives considered |
|---|---|---|
| Backend | Django 5.2 + DRF | FastAPI (rejected: the brief requires Django) |
| Frontend | React 19 + Vite + TypeScript (strict) | Next.js (rejected: everything renders in the browser and there's no SEO need; a static build lets Django serve one origin) |
| Map renderer | MapLibre GL JS via `react-map-gl/maplibre` | Leaflet (CPU rendering, weak heatmap); Mapbox GL (proprietary, needs a token); deck.gl (unnecessary complexity at ~1k points) |
| Base map | OpenFreeMap vector styles | CARTO, MapTiler, Stadia (need a key or a commercial license); Protomaps self-hosted (heavy setup) |
| Routing | Valhalla `truck` (public FOSSGIS server) | OSRM (car profile only: used as the fallback); ORS / HERE / GraphHopper truck (need a key) |
| Weather | Open-Meteo hourly forecast | NWS (US-only, one point per call, no batching); Tomorrow.io / OpenWeather (need a key) |
| Geocoding | Photon (komoot) | Nominatim (1 request/second policy, no autocomplete use) |
| API types | `drf-spectacular` → OpenAPI → `openapi-typescript` | Hand-written types (drift between backend and frontend) |
| Persistence | None | Postgres (nothing to store) |
| Background jobs | None | Celery (a request takes ~3 s; there's no need) |

---

## 9. External providers

| Provider | Use | Key | Limits and policy | Mitigation |
|---|---|---|---|---|
| OpenFreeMap | Base map tiles and styles | No | Free, no stated limit | Style URL is configurable through an env var |
| Valhalla (valhalla1.openstreetmap.de) | Truck routes and alternates | No | Fair use on a public demo server; straight-line trip span ≤ 1,500 km (932 mi) | Cache, ≤ 2 parallel requests, OSRM for longer trips and on failure, base URL configurable (can be self-hosted without the cap) |
| OSRM (router.project-osrm.org) | Long trips and routing fallback | No | Demo server, ~1 request/second | Used for trips over 930 mi and on fallback; car network, so the response is marked `truck_aware: false` |
| Open-Meteo | Hourly forecast | No | Free for non-commercial use; each location counts as a call: 600/min, 5k/h, 10k/day | Cell rounding, batching, 30 min cache, per-plan budget (§7.3). A commercial key is supported via an optional env var. |
| Photon | Geocoding, autocomplete and reverse geocoding | No | Fair use | 300 ms debounce, at least 3 characters, 24 h cache, results biased towards the user's location or map view, 2.5 s timeout + circuit breaker |
| Geoapify | Street and address search, first when keyed (autocomplete) | Optional, free | 3,000 requests/day, 5/second; attribution | Left out without `GEOAPIFY_API_KEY`; Photon takes over if it fails; 3 s timeout + circuit breaker; nearby bias; 24 h cache. The key goes in the query string, which is never logged |
| Open-Meteo geocoding | Geocoding fallback (cities and towns) | No | Free for non-commercial use | Used only while the street searches are failing; a trailing qualifier ("Springfield, IL", "Paris, France") ranks matching places first; with a nearby point, nearer places rank first; matches on alternate names are dropped when real name matches exist |
| Nominatim | Reverse geocoding fallback | No | At most 1 request/second, a valid User-Agent, no bulk use | Only after Photon fails; requests spaced 1 s apart in the process; 24 h cache |

All providers sit behind adapter interfaces (`RoutingProvider`, `WeatherProvider`, `Geocoder`). Swapping one in, for example HERE Truck Routing, is a single new file plus a setting.

---

## 10. API contract

**General conventions:**
- Base path `/api/v1`. JSON in and out.
- Distances in miles; speeds in mph; rain and snow in in/hr; temperature in °F.
- Times are ISO-8601 UTC strings or unix seconds where noted.
- The OpenAPI schema is served at `/api/v1/schema/`.

### 10.1 `GET /api/v1/geocode?q=<text>&limit=5`

`q` is 2–200 characters; `limit` is 1–10 (default 5). Optional `lat` and `lon` (together) rank places near that point first: the frontend sends the user's location, or the map's centre once zoomed in. Results are worldwide; US places are labelled "City, ST", others "Name, Region, Country".

```json
{ "results": [ { "label": "Dallas, TX", "lat": 32.7763, "lon": -96.7969 } ], "limited": false }
```

`limited` is true when every street-capable geocoder failed and only cities and towns were searched (§7.2).

### 10.1a `GET /api/v1/reverse-geocode?lat=<lat>&lon=<lon>`

Names a point (for "My location" and places picked on the map). It always answers 200: when no provider can name the point, the label is its coordinates.

```json
{ "label": "Connaught Place, New Delhi, India", "lat": 28.6315, "lon": 77.2167 }
```

### 10.2 `POST /api/v1/plan`

Request:

```json
{
  "origin":      { "text": "Chicago, IL", "lat": 41.8781, "lon": -87.6298 },
  "destination": { "text": "Denver, CO" },
  "departure":   "2026-12-09T14:00:00Z",
  "load_lb":     38000,
  "interval_mi": 25,
  "apply_hos":   true
}
```

Response (abbreviated):

```json
{
  "origin":      { "label": "Chicago, Illinois, US", "lat": 41.8781, "lon": -87.6298 },
  "destination": { "label": "Denver, Colorado, US", "lat": 39.7392, "lon": -104.9903 },
  "departure": "2026-12-09T14:00:00Z",
  "load_lb": 38000, "interval_mi": 25, "apply_hos": true,
  "provider": "valhalla",
  "truck_aware": true,
  "driving_rules": "US",
  "routes": [
    {
      "id": "A",
      "via": "I-80 / I-76",
      "distance_mi": 1004.2,
      "drive_seconds": 59820,
      "total_seconds": 99420,
      "arrival": "2026-12-10T17:37:00Z",
      "geometry": [[-87.62980, 41.87810], "..."],
      "vertex_offsets_s": [0, "..."],
      "risk_segments": [ { "level": 0, "coords": [[-87.6, 41.8], "..."] } ],
      "checkpoints": [
        {
          "seq": 0, "mile": 0.0, "lat": 41.8781, "lon": -87.6298,
          "eta": "2026-12-09T14:00:00Z",
          "coverage_mi": [0.0, 12.5],
          "weather": { "wind_mph": 18.4, "gust_mph": 29.0, "rain_in_hr": 0.00,
                       "snow_in_hr": 0.12, "temp_f": 27.1, "code": 71, "summary": "Slight snow" },
          "level": 0,
          "dominant": "wind",
          "factors": [
            { "condition": "wind", "value": 18.4, "level": 0, "rule": "THRESHOLD" },
            { "condition": "snow", "value": 0.12, "level": 0, "rule": "THRESHOLD" }
          ]
        }
      ],
      "stops": [ { "type": "break", "mile": 512.3, "lat": 41.1, "lon": -98.2,
                   "start": "2026-12-09T22:00:00Z", "end": "2026-12-09T22:30:00Z" } ],
      "metrics": {
        "miles_by_level": { "low": 880.2, "moderate": 74.0, "high": 50.0, "severe": 0.0, "no_travel": 0.0 },
        "avg_risk": 0.17,
        "max_level": 2,
        "worst_checkpoint_seq": 31
      },
      "rank": 1,
      "recommended": true
    }
  ],
  "recommendation": {
    "route_id": "A",
    "verdict": "CAUTION",
    "criterion": "severe_mi",
    "reason": "0 Severe miles vs 42.5 on Route B",
    "runner_up_id": "B", "winner_value": 0.0, "runner_up_value": 42.5,
    "ranking": ["A", "B", "C"]
  },
  "heatmap_grid": { "step_deg": 0.25, "nodes": [[-87.75, 41.75], "..."] },
  "warnings": []
}
```

`via` names the route's two longest roads in a form anyone can read: the Latin-script part of a road's name ("Bundelkhand Expressway बुंदेलखंड एक्सप्रेसवे" → "Bundelkhand Expressway"), otherwise its number ("NH0102"; bare digits as "Road 44"). A road with neither is left out, and `via` is empty when none remain (`modules/routing/names.py`).

`criterion` is the first rule of §6.5 that separated the winner from the runner-up (`no_travel_mi`, `severe_mi`, `high_mi`, `avg_risk`, `total_seconds`, `distance_mi`), or `only_route` / `identical`. `heatmap_grid` is `null` (with a `HEATMAP_UNAVAILABLE` warning) only if the corridor cannot fit the node cap even at 2°.

Warnings never block the plan. Each is `{code, message, gross_lb, limit_lb}`: the message is written in US units, and the weight notices also carry their numbers (`null` otherwise) so the app shows them in the units on screen (`features/planner/notices.ts`).

| Code | When |
|---|---|
| `OVERWEIGHT` | Load + tare exceeds the region's legal gross weight: 80,000 lb in the US, 40 t in Europe (an overweight permit is required) |
| `RULES_ASSUMED` | The trip starts outside the US and Europe, so rest breaks follow US rules (§6.3) |
| `NO_TRUCK_PROFILE` | Trip longer than the truck router supports; OSRM car network used |
| `NO_TRUCK_ROUTE` | No truck-legal road reaches an end point; OSRM car network used |
| `PROVIDER_FALLBACK` | Truck router failed; OSRM car network used |
| `FEWER_ROUTES` | Fewer than 3 distinct routes exist |
| `HEATMAP_UNAVAILABLE` | See above |

### 10.3 `POST /api/v1/heatmap`

Request: `{ "step_deg": 0.25, "nodes": [[lon, lat], …], "departure": "…", "load_lb": 38000 }`

Response:

```json
{ "start": 1765288800, "hours": 49, "step_deg": 0.25, "nodes": [[-87.75, 41.75], "…"],
  "values": [[0.12, 0.15, "… 49 values"], "… one row per node"] }
```

`nodes` echoes the validated nodes in the order of `values`. Values are rounded to 2 decimals. 200 nodes × 49 values is about 10k numbers (≈ 50 KB raw, a fraction of that gzipped; JSON responses are gzip-compressed).

### 10.4 Errors

Every error uses the same shape (`Error` in the OpenAPI schema, so the client is typed for it); `VALIDATION_ERROR` adds a `fields` map with one message per bad field:

```json
{ "error": { "code": "LOCATION_NOT_FOUND", "message": "Couldn't find “Springfeld”.", "field": "destination" } }
```

| HTTP | Code | When |
|---|---|---|
| 400 | `VALIDATION_ERROR` | Bad or missing fields (one error per field) |
| 422 | `LOCATION_NOT_FOUND` | Geocoding returned nothing |
| 422 | `SAME_LOCATION` | Origin and destination are within 1 mi of each other |
| 422 | `NO_ROUTE` | No drivable route exists (for example across a sea), or a point is more than 5 km from any road |
| 422 | `TRIP_TOO_LONG` | Route is longer than 3,500 mi |
| 422 | `INTERVAL_TOO_FINE` | The trip needs more forecast points than the weather budget allows at this spacing (§7.3); the message names a wider spacing |
| 422 | `OUTSIDE_FORECAST_HORIZON` | Arrival (or departure + 48 h for the heatmap) falls after the end of the forecast |
| 429 | `RATE_LIMITED` | Our rate limit was exceeded |
| 502 | `UPSTREAM_UNAVAILABLE` | A provider failed after retries |
| 503 | `UPSTREAM_RATE_LIMITED` | A provider's free-tier limit was hit; sent with `Retry-After` |
| 504 | `UPSTREAM_TIMEOUT` | A provider timed out |

---

## 11. Backend design

### 11.1 Layers

| Layer | Contents | Rules |
|---|---|---|
| `views.py` | HTTP only: parse the request with a serializer, call the service, serialize the result | No business logic |
| `serializers.py` | Request validation, response shape | Also the source of the OpenAPI schema |
| `service.py` | Orchestration, caching, parallelism | Reaches providers only through interfaces |
| `providers/` | One adapter per external API | Translate the provider's payload into our dataclasses; nothing else |
| Pure domain (`rules.py`, `recommend.py`, `eta.py`, `checkpoints.py`, `heatmap.py`, `shared/geo.py`) | Pure functions on frozen dataclasses | No I/O, no Django imports. 100% unit-testable. |

### 11.2 Core types (frozen dataclasses)

`LatLon`, `RouteGeometry` (coordinates, cumulative miles, cumulative driving seconds), `Checkpoint`, `WeatherSample`, `RiskAssessment` (level, factors), `RouteMetrics`, `Recommendation`, `HosStop`.

### 11.3 Concurrency

All views are synchronous. Upstream fan-out uses a shared `httpx.Client` (with connection pooling) and a bounded `ThreadPoolExecutor`. Gunicorn runs with 2 workers × 4 threads.

### 11.4 Configuration

Every setting comes from environment variables, documented in `.env.example`:

| Variable | Purpose |
|---|---|
| `DJANGO_SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS` | Standard Django settings |
| `VALHALLA_URL`, `OSRM_URL`, `OPEN_METEO_URL`, `PHOTON_URL`, `OPEN_METEO_GEOCODING_URL` | Provider base URLs |
| `OPEN_METEO_API_KEY` | Optional, for commercial use |
| `GEOAPIFY_API_KEY` | Optional free key: street search while Photon is down (§7.2) |
| `REDIS_URL` | Optional cache backend |
| `TRUCK_TARE_LB` (35000), `TRUCK_MAX_MPH` (65) | Truck model assumptions |
| `MAX_TRIP_MI` (3500), `HEATMAP_MAX_NODES` (200), `WEATHER_MAX_POINTS` (350) | Limits (the last two protect the weather budget, §7.3) |
| `RATE_LIMIT_PLAN`, `RATE_LIMIT_HEATMAP`, `RATE_LIMIT_GEOCODE` | Our own per-IP rate limits |
| `AI_BRIEFING_ENABLED`, `ANTHROPIC_API_KEY` | Optional, see §19 |

---

## 12. Frontend design

### 12.1 Component tree

```
App ── TripDraftProvider (origin and destination being edited, pick mode, user location, map centre)
     └─ SelectionProvider (selected route, focused checkpoint)
     └─ PlaybackProvider (slider time and play/pause: a time context and a stable controls context)
├─ PlannerPanel (left sidebar)
│   ├─ UnitSwitch (mi · lb / km · kg, in the panel header)
│   ├─ TripForm ── PlaceInput ×2 (combobox autocomplete, My location, On map), departure, load,
│   │              interval, HOS toggle
│   ├─ RecommendationBanner (verdict + reason) and Notices (API warnings)
│   ├─ RouteCards ── RouteCard ×3 (radio group: metrics, RiskBar, worst checkpoint)
│   └─ CheckpointTable (selected route; checkpoints and HOS stops in driving order;
│                       each mile is a "show on the map" button)
└─ MapPanel
    ├─ LazyMapView (ErrorBoundary + Suspense: MapLibre loads after the planner)
    │   └─ MapView (react-map-gl/maplibre; fits the plan, routes clicks and hover,
    │               reports a missing WebGL or a failed base map)
    │   ├─ PlanLayers (GeoJSON sources and layers: white casing, grey inactive routes,
    │   │              risk segments and checkpoint circles of the selected route,
    │   │              a wide invisible hit line per route, a ring on hovered/focused checkpoints)
    │   ├─ PlaceMarkers (draggable origin/destination pins, before and after planning; the
    │   │               "you are here" dot)
    │   ├─ PlanMarkers (HTML markers: route letter buttons, HOS stop pills)
    │   ├─ CheckpointPopup (click or table pick) and CheckpointTooltip (hover)
    │   ├─ Legend (risk colours of the selected route, "other routes")
    │   ├─ HeatmapLayers (one heatmap layer per forecast hour, under the routes)
    │   └─ TruckMarker (the selected route's truck at the slider time)
    ├─ TimelineBar (play/pause, slider from departure to arrival (≥ 48 h) in 15 min steps, time and truck readout,
    │               heatmap switch with loading, error and retry states)
    ├─ StyleSwitcher (Positron · Bright · Liberty · Dark · Fiord)
    └─ phones only: PhoneBar (trip + Edit) and BottomSheet (PlanOutput: verdict, cards, table)
```

Map layer styles live in `features/map/layerStyle.ts`, and the plan → GeoJSON builders in `features/map/geojson.ts` (pure, unit-tested). The risk colour `match` expression is checked by running it through MapLibre's own style-spec compiler in a test.

### 12.2 State

- **Server state:** TanStack Query (`usePlan`, `useHeatmap`, `useGeocode`) handles caching and cancellation. The plan query is keyed by the whole request: submitting a changed request aborts the one in flight (the latest wins), and submitting the same request again joins it instead of sending a duplicate. Plans are never retried automatically (most errors are about the input, and a rate limit only gets worse); transient failures show a **Try again** button.
- **Geocoding:** 300 ms debounce, at least 3 characters, cached for an hour per query; the previous suggestions stay visible while the next ones load.
- **Errors:** the API's `field` puts an error on its input (for example `LOCATION_NOT_FOUND` on the destination); editing that input clears it. Other errors show in a banner. The form checks the same rules as the API before sending (§13).
- **Selection:** a new plan selects its recommended route; the user's pick is kept only while it exists in the current plan. The panel and the map share it through `SelectionProvider`: picking a card, a route letter or a route line on the map all call the same `select`, so the card, the map and the table always agree (FR-7). A card selected from the map scrolls into view in the panel (only as far as needed, and without animation under `prefers-reduced-motion`).
- **Focused checkpoint:** clicking a checkpoint on the map, or its mile in the table, focuses it: the map opens its popup (panning only if it is off screen), rings it, and the table highlights and reveals its row (`aria-current`). Focus belongs to one route, so selecting another route clears it.
- **Trip draft (D-22):** the origin and destination live in `TripDraftProvider`, not in the form, because the map edits them too. Each is `{ text, point? }`: a point means an exact place (picked suggestion, My location, map tap or drag), so the API skips geocoding it. The draft also holds the pick mode ("tap the map to set the destination"; Esc cancels), the user's location (asked for only on a click, or used silently if permission was already granted) and the map centre, rounded to 1° so panning doesn't refetch suggestions.
  - A tapped or dragged point shows its coordinates at once and its name when reverse geocoding answers, unless the user has moved it again meanwhile.
  - Dragging a pin of a planned trip plans it again from the new place. A place typed as free text adopts the server's name and point after planning, so its pin can be dragged too.
  - The camera follows the draft: a new point is brought into view (both points framed once both exist), but it never moves when every point is already on screen.
- **Display units:** `lib/units.ts` holds the system (`imperial` or `metric`) in a tiny external store, remembered in `localStorage`. The default is imperial where roads are measured in miles (US, Liberia, Myanmar, from the browser's locale) and metric elsewhere. Every number on screen goes through it; the API stays imperial, and server-written messages (reasons, warnings) keep its units. In metric, a risk explanation shows the rule's own value in brackets ("Wind 61 km/h (38.0 mph)"), so the threshold stays checkable against §5. A typed load keeps the unit it was typed in: switching units never changes a number the user entered.
- **Phone layout (≤ 800 px, D-24):** two full screens instead of a squeezed map over a form.
  - **Form screen:** the planner fills the screen and "Plan routes" stays pinned at the bottom. The map is already loaded behind it (made `inert`), so it keeps its size and frames the plan while the form is still showing. "On map" shows the map alone with the hint at the bottom; the tap fills the field and returns to the form.
  - **Planning:** the form stays while the plan loads and opens the map only when it succeeds, once per submit. A failure stays on the form: a field error on its field, any other error scrolled into view under the form.
  - **Map screen:** a top bar with the trip and **Edit**; the map; the timeline; and a bottom sheet with three heights (the verdict; 55% for the route cards; full height under the top bar for the checkpoint list). The handle is a button that steps through the heights, the sheet can be dragged (height set directly during the drag, snapped to the nearest height in the direction of the throw on release), and Escape shrinks it. Each new request opens it at the verdict; picking a checkpoint shrinks it so the popup shows. The timeline hides while the sheet is open past its smallest height.
  - **Back button:** opening the map pushes a history entry, so the phone's back button (or Edit) returns to the form, with everything typed still there, instead of leaving the app.
  - **Map insets:** plans are framed, and picked checkpoints centred, in the band between the top bar and the sheet (`MapView`'s `insets`, scaled down on short screens).
- **UI state:** a small React context for the selection and focus; `mapStyle` in the workspace.
- **Slider time:** `PlaybackProvider` holds the hours after departure and drives playback with a requestAnimationFrame loop (48 h in 24 s; a long frame gap, such as a background tab, doesn't jump ahead). Time and controls are separate contexts: only the slider, the heatmap layers and the truck read the time, so playback re-renders those three and never the map or the panel. A new plan resets the time to departure. The slider's span follows the selected route (`timelineRange`: the end is its total time rounded up to the hour, at least 48 h, plus the arrival); the app sets it with `setRange`, which also pulls a later time back to the new end. Playback stops at the arrival, or at the end when it starts after the arrival or is asked to play through. The bar is drawn behind a transparent range input (the trip, the progress, the arrival mark, the forecast after it), inset by half the thumb so a share of the bar is the same point as the thumb's centre. Ticks fall every 12 h on 48 h and every 24 h or more on longer trips.
- **Loading and failure states:**
  - While a plan is fetching, the map shows "Planning routes…" (the panel announces the same thing to screen readers).
  - The map can fail in three ways, and none of them blocks the planner, which holds every fact the map shows.
    - **Its code fails to load or it throws.** An error boundary says so and offers **Try again**. Each retry builds a fresh lazy loader, because React caches a failed import.
    - **The browser has no WebGL.** The map area explains this and points to the planner.
    - **The base map style or tiles fail.** A notice with **Try again** appears over the map.
- **Heatmap on demand:** the heatmap is fetched when the user switches it on (each node is one call against the weather quota, §7.3), then kept for the session. Its status (off, loading, ready, error with retry, unavailable when the plan has no grid) shows on the switch; the routes never wait for it.

### 12.3 Map performance techniques

1. **Sources are set once per plan.** Changing selection, hover or the slider never re-adds a source or layer. It only calls `setPaintProperty` / `setFilter` / `setFeatureState`.
2. **Heatmap animation is a cross-fade of hour layers (D-21).**
   - Each node feature carries properties `h0…h48`: the risk index of that hour as a kernel weight, `(index + 0.5) / 5.5`, so calm weather still shows as "covered".
   - There is one heatmap layer per hour, each with the fixed weight `['get', 'hK']`, all added once. For slider value `t = k + f` (forecast hours), layer `k` shows at `α(1−f)/(1−αf)` with layer `k+1` above it at `αf`: composited, the two blend linearly at a constant total opacity α.
   - Opacity is a uniform, so MapLibre redraws in the same frame with no tile layout, and layers at opacity 0 skip their offscreen pass entirely. Interpolating `heatmap-weight` instead would be a data-driven change, which MapLibre sends back through the worker to lay out the tiles again on every slider move.
   - Measured: one slider step costs 0.5 ms of main-thread time (p95 2.1 ms), and moving the slider makes no network requests.
3. **Heatmap radius follows the zoom level** (an exponential base-2 interpolation) at 3 lattice steps (σ = one step, so the band has no stair-step edges). `heatmap-intensity` is set from MapLibre's kernel (a Gaussian with σ = r/3 and peak 0.3989) and the corridor's latitude (Mercator stretches the lattice north–south), so that inside the corridor the density equals the node weight and the colour ramp can put each level's colour at the middle of its band. A unit test sums the kernel over a lattice to check this. Past a 300 px kernel the heatmap fades out (at 600 px it is off): zoomed in that far it would only be a blur, and an expensive one.
4. **Truck marker:** `vertex_offsets_s` is elapsed time with breaks included, so each vertex is first mapped to driving time (elapsed minus the stop time already spent), and so is the slider time; a binary search and linear interpolation then place the truck. It stands still during a break or rest and waits at the destination after arrival. It is a single HTML marker moved with `setLngLat`.
5. **Smaller payloads:** geometry is simplified on the server (Douglas–Peucker, about 30 m tolerance), with coordinates at 5 decimals.
6. **Re-hydrating after a style switch:** react-map-gl re-adds its `<Source>`/`<Layer>` children when the new style loads, from GeoJSON already in memory (no refetch, no new API call), and the camera stays where it is. HTML markers (route letters, stops, pins) are not part of the style, so they never flicker. Selection and slider state live in React and are untouched.
7. **Heatmap loads separately:** routes appear as soon as `/plan` returns, and the heatmap fades in (0.5 s, instant under reduced motion) when `/heatmap` resolves. Its layers are mounted with the plan, before the route layers and with an empty source, so they always sit underneath, also after a style switch re-adds everything in order.
8. **Hover is cheap:** mouse moves fire constantly, so hover state only updates when the feature under the pointer changes, and the hover highlight is a filter change, not new data. Only two layers are interactive (`checkpoints` and the invisible `route-hit`); the hit line is 18 px wide so a route is easy to click at any zoom.
9. **Route labels don't overlap:** each letter goes on the stretch of its route no other route uses, placed best route first, each kept at least 1.5° from the labels already placed when its route allows it.

### 12.4 Long tables

The checkpoint table is not virtualized. The weather budget (§7.3) caps a route at a few hundred rows, and each row uses `content-visibility: auto`, so the browser skips layout and paint for rows that are off screen. That keeps native table semantics, find-in-page and screen-reader navigation, which a windowed list would break.

### 12.5 Accessibility

- Place inputs follow the WAI-ARIA combobox pattern (arrow keys, Enter, Escape, `aria-activedescendant`).
- Route cards and the interval and style controls are native radio groups, so they work with the keyboard and announce their state.
- The risk bar has a text equivalent ("Miles by risk: Low 1,011 mi, Moderate 50 mi"). Risk is always shown as a label, never by colour alone.
- Results are in a polite live region. Field errors use `role="alert"` and `aria-invalid`, and focus moves to the first invalid field once the errors have rendered. A test checks the focus move.
- The timeline slider is a native range input (arrow keys move 15 minutes, PageUp/PageDown 3 hours) whose spoken value gives the time, the time since departure and where the truck is ("Wed 3:15 AM, 6 h 15 min after departure. Truck A at 382 mi"). Play/pause and the heatmap switch are buttons with `aria-label` / `aria-pressed`; a heatmap failure is announced with its retry.
- On the map, route letters are buttons (`aria-pressed`, "Route A, recommended"), so a keyboard user can select a route there too. Pins, stop pills and checkpoint circles are hidden from screen readers: the panel lists the same facts as text, and each table row has a "Show mile N on the map" button that opens the map popup.
- The layout stacks on narrow screens, with the map kept in view above the planner. The risk legend stays visible there as a compact row.
- Risk chip text is mixed toward black, so every level has at least 5.1:1 contrast on its tint.
- **Checked with axe-core:**
  - Live, on the plan view with the heatmap and a popup open, and on a form with errors: 0 violations.
  - In unit tests, on the planner (with field errors and with a plan) and on every timeline state.

### 12.6 Visual language

| Level | Color | Notes |
|---|---|---|
| Low | `#16a34a` green | |
| Moderate | `#eab308` yellow | |
| High | `#f97316` orange | |
| Severe | `#dc2626` red | |
| No Travel | `#7e22ce` purple | Follows the weather convention of purple/magenta for extreme. Visible on both light and dark styles, unlike black. |

- Route identity uses letters (A/B/C) on the map and on the cards, not colors, so it never clashes with risk colors.
- Default style is **Positron**. Liberty and Bright draw roads in yellow and orange, which compete with the risk palette. They're still offered, but the overlays get a white casing.
- "3D" is not offered: it's Liberty plus building extrusions, which is meaningless at highway zoom levels.

**Type, spacing and shape.** One set of tokens in `styles/global.css`; stylesheets use only those (the colours above are unchanged).

| Token group | Values |
|---|---|
| Font | Inter, self-hosted (`@fontsource/inter`), weights 400 / 500 / 600 / 700 only; the browser downloads only the character subsets a page uses |
| Text (size / line height) | caption 12 / 16 (hints, chips, labels), body-sm 14 / 20 (the workhorse: labels, buttons, table cells), body 16 / 24 (inputs), title-sm 18 / 28 (page title, verdict), title 20 / 28, title-lg 24 / 32. Nothing under 12px except the timeline's hour ticks (11px). Hierarchy comes from weight and the muted colour; headings use -0.01em tracking. |
| Spacing | 2, 4, 6, 8, 12, 16, 20, 24, 32, 40 px; most gaps 8 or 12, sections 16 or 20, panel gutter 16 |
| Radius | cards, popups and floating panels 16; segmented tracks and inner panels 12 (selected segment 10); buttons, inputs and chips 8; pills, badges and round buttons fully round |
| Sizes | inputs 40 high with 16px text; buttons 36 (primary 40); segments, link buttons and the smallest targets 32; table rows at least 48; checkbox 20; status chips 24 |

`node scripts/check-design.mjs` runs with `pnpm lint` and fails the build on a text size that isn't a token, the 11px size outside the timeline, or a font weight that isn't loaded.

---

## 13. Validation and edge cases

| Case | Behavior |
|---|---|
| Free text not picked from the suggestions | Geocode on the server; use the top result; if none, `LOCATION_NOT_FOUND` |
| Places with no road between them (across a sea), or a point far from any road | `NO_ROUTE`, saying why |
| Point inside a truck-restricted city centre | Valhalla retried with a 1 km snap; failing that, OSRM with `NO_TRUCK_ROUTE` |
| Trip starts outside the US and Europe | US rest rules, with `RULES_ASSUMED`; no weight limit is checked or claimed |
| Location blocked, unavailable, timed out or on an insecure page | The field explains it; typing, picking on the map and suggestions still work |
| Reverse geocoding fails | The point is kept and labelled by its coordinates |
| Origin ≈ destination (< 1 mi) | `SAME_LOCATION` |
| Departure more than 15 min in the past | `VALIDATION_ERROR` |
| Departure more than 7 days ahead | `VALIDATION_ERROR` (leaves room for the trip plus the 48 h heatmap within the ~16-day forecast) |
| Arrival after the end of the forecast | `OUTSIDE_FORECAST_HORIZON` |
| Load < 0 or > 80,000 lb (36,287 kg), or not a number | `VALIDATION_ERROR` (the message uses the unit the load was typed in) |
| Load + tare over the region's legal gross weight | Allowed, with a warning that an overweight permit is required |
| Interval not in {10, 25, 50} | `VALIDATION_ERROR` |
| Route longer than 3,500 mi | `TRIP_TOO_LONG` |
| Fewer than 3 distinct routes possible | Return what exists, with a warning |
| Valhalla down | OSRM fallback (no weight-aware routing), with `PROVIDER_FALLBACK` |
| Straight-line trip span > 930 mi | OSRM (the public Valhalla server's cap), with `NO_TRUCK_PROFILE` |
| Too many forecast points for the interval (very long trip at 10 mi) | `INTERVAL_TOO_FINE`, naming the next wider spacing |
| A provider's free-tier limit reached | `503 UPSTREAM_RATE_LIMITED` with `Retry-After`, at once |
| Photon unreachable | With a Geoapify key, nothing: Geoapify is asked first. Without one, Open-Meteo geocoding (cities and towns) and the input says street search is down; Photon skipped for 5 min |
| Any checkpoint missing weather | `502`. We never rank on partial data. |
| Heatmap request fails | Routes still shown; retry button on the map |
| Every route has No Travel miles | Verdict `NO_SAFE_ROUTE`, red banner: "Delay departure until conditions clear". A **Watch the next 48 hours on the map** button switches the heatmap on and plays the timeline. |
| Every route has Severe miles | Verdict `SEVERE`, with the same button |
| Browser without WebGL | The map area explains it; the planner works in full |
| Map code or base map fails to load | Message with **Try again** (§12.2); the planner works in full |
| Weather value exactly on a boundary | Per §5.2. Covered by tests. |
| Trip crosses time zones | All times in UTC internally; displayed in the browser's time zone with its abbreviation |
| User changes the interval mid-request | The previous request is aborted and the latest wins |
| Double-click on "Plan" | The identical request joins the one in flight; nothing is sent twice |
| Phone: plan fails | Stays on the form with the reason in view; the map opens only on success |
| Phone: back button on the map | Returns to the form with every value kept |

---

## 14. Security

- **No accounts and no stored user data.** Inputs are used only for the request and for an anonymous cache.
- **Rate limiting** (DRF throttles, per IP): plan 20/min, heatmap 30/min, geocode 60/min.
- **Strict validation** on every input, including bounded sizes (for example, heatmap nodes ≤ `HEATMAP_MAX_NODES`, lattice-aligned and inside the service bounds).
- **Same-origin deployment:** CORS is enabled only for the local Vite dev server.
- **Django security settings in production:** `DEBUG=False`, `SECURE_*` headers, HSTS behind the proxy, a strict `ALLOWED_HOSTS`, and a secret key from the environment.
- **Upstream URLs come only from settings,** never from user input, so the server can't be made to call arbitrary URLs (SSRF).
- **Dependency checks:** `pip-audit` and `pnpm audit` run in CI.

---

## 15. Testing strategy

| Level | Tool | What it covers | Target |
|---|---|---|---|
| Domain unit | pytest (parametrized tables) | Every threshold boundary (24.9/25.0/34.9/35.0…), every load-rule boundary (30,000 vs 30,001; 40,000 vs 40,001), rounding before classification, the continuous index agreeing with the level, ranking order for each criterion, tie-breaks, verdicts, HOS conversion (0, 8 h, 8 h + 1 s, 11 h, 11 h + 1 s, 22 h…), sampling and coverage adding up to `D`, forecast interpolation and precipitation buckets | ≥ 95% line coverage of the domain modules |
| Service | pytest + recorded provider fixtures | Orchestration, fallback to OSRM, via-waypoint generation, deduplication, cache behavior, error mapping | All error codes exercised |
| API | DRF `APIClient` | Request validation, response schema matches OpenAPI, throttling | |
| Contract | CI check | The generated `api-client` is up to date with the backend schema | Fails CI if stale |
| Frontend unit | Vitest | Formatters, risk helpers, truck position interpolation, building the heatmap expression | |
| Frontend component | Vitest + Testing Library | Form validation, keyboard use of the slider, card ↔ map selection | |
| Smoke (manual / opt-in) | `make smoke` | One live plan against real providers | Run before recording the Loom video |

**Golden scenarios** are documented in `docs/` and used in the Loom walkthrough:
1. Chicago → Denver, 38,000 lb (a long trip with HOS stops)
2. Dallas → Houston (short; shows the alternate-route generation)
3. A synthetic windstorm fixture showing the load rule flipping Severe → No Travel at 30,001 lb

---

## 16. Code quality and tooling

- **Python:**
  - `ruff` (lint and format), `mypy --strict` on `src/modules`, `pytest` + `pytest-django`
  - Dependencies managed with `uv`
- **TypeScript:**
  - `strict: true` + `noUncheckedIndexedAccess`, oxlint (react, react-hooks, jsx-a11y, import, vitest rules; the Vite default and ~50× faster than ESLint), Prettier, Vitest
  - `pnpm` workspaces
- **Pre-commit:** ruff, mypy (staged files), prettier, oxlint, end-of-file and trailing-whitespace checks.
- **CI (GitHub Actions)** runs two parallel jobs on every push and PR:
  - **api:** lint → typecheck → test (with coverage) → `pip-audit`
  - **web:** lint → typecheck → test → build → bundle-size check, plus the API-client drift check
- **Conventions:**
  - Conventional Commits; small PRs, one feature per module
  - Docstrings on public domain functions that cite the §5/§6 rule they implement
  - No magic numbers: thresholds live in one constants module that mirrors §5

---

## 17. Repository structure

```
spotter-weather-routing/
├── apps/
│   ├── api/                      # Django + DRF
│   │   ├── src/
│   │   │   ├── config/           # settings.py (env-driven), urls.py, wsgi.py
│   │   │   ├── core/             # exceptions.py, http.py, cache.py, logging.py
│   │   │   └── modules/
│   │   │       ├── shared/       # geo.py (haversine, interpolation, simplification)
│   │   │       ├── geocoding/    # views, serializers, service, providers/photon.py
│   │   │       ├── routing/      # service, alternates.py, providers/valhalla.py, osrm.py
│   │   │       ├── weather/      # service, sampling.py, providers/open_meteo.py
│   │   │       ├── risk/         # rules.py, recommend.py           (pure)
│   │   │       └── trips/        # views, serializers, service, eta.py, checkpoints.py, heatmap.py
│   │   ├── tests/                # unit/, integration/, fixtures/, conftest.py
│   │   ├── manage.py
│   │   └── pyproject.toml
│   └── web/                      # React + Vite + TS
│       └── src/
│           ├── features/planner/
│           ├── features/map/
│           ├── lib/              # api.ts, format.ts, risk.ts, time.ts
│           ├── hooks/
│           └── styles/
├── packages/api-client/          # generated TS types from OpenAPI
├── infra/
│   ├── docker/Dockerfile         # multi-stage: web build → Python runtime
│   └── docker-compose.yml
├── docs/
│   ├── DESIGN.md                 # this document
│   ├── decisions/                # one file per decision in §22
│   └── loom-script.md
├── .github/workflows/ci.yml
├── .github/PULL_REQUEST_TEMPLATE.md
├── pyproject.toml · package.json · pnpm-workspace.yaml
├── Makefile · .pre-commit-config.yaml · .env.example
└── README.md · CHANGELOG.md · LICENSE
```

**`make` targets:**

| Target | Does |
|---|---|
| `make setup` | Install everything |
| `make dev` | API on :8000 + Vite on :5173 with a proxy |
| `make test`, `make lint`, `make types` | Checks |
| `make client` | Regenerate the API types |
| `make build` | Production build |
| `make docker` | Build and run the production image locally |

---

## 18. Deployment

- **One container** (`infra/docker/Dockerfile`, built from the repository root):
  - Stage 1 builds the web app with Node 24 and pnpm.
  - Stage 2 is Python 3.12-slim with the locked dependencies (uv). The built assets are pre-compressed (gzip + Brotli) at build time and served by WhiteNoise: hashed files as `immutable`, the HTML shell as `no-cache` (§7.1).
  - Gunicorn serves Django: 2 workers × 4 threads, 120 s timeout (a cold plan waits on many forecasts). It runs as a non-root user.
  - `make docker` builds and runs the same image locally (`infra/docker-compose.yml`, plain HTTP).
- **Host:** Render web service, defined in the `render.yaml` blueprint at the repository root.
  - Render generates `DJANGO_SECRET_KEY`; the app trusts the host Render names in `RENDER_EXTERNAL_HOSTNAME`, so a deploy needs no hand-written settings.
  - The free tier sleeps after inactivity, so the first request after idle takes about 50 s. The README says so, and we warm the app up before sharing the link or recording the Loom video.
  - Any Docker host (Railway, Fly.io) works the same way, with `DJANGO_SECRET_KEY` and `ALLOWED_HOSTS` set.
- **Health check:** `/api/v1/health/`. It is answered by the first middleware, before the host and HTTPS checks: a platform's probe may name the container by its internal address over plain HTTP, and would otherwise get a 400 or a redirect.
- **Environment:** see §11.4. No secrets are required for the default configuration.

---

## 19. Optional: AI trip briefing

**Principle: AI narrates, rules decide.** This is built last, and only if every earlier milestone is done.

- **When it runs:** after ranking, if `AI_BRIEFING_ENABLED` is set and an API key exists.
- **Input:** a compact JSON of computed facts only (verdict, reason, worst checkpoints with ETA and place, HOS stops).
- **Output:** three plain sentences for the driver.
- **Guardrails:**
  - The briefing **cannot change** a level, the ranking or the verdict. It is display-only.
  - A 2 s timeout, and the output is checked to quote only numbers present in the input.
  - If disabled or failed, a deterministic template produces the same three sentences from the same facts.
- **Model:** a small, fast Claude model (Haiku class), called from the backend only. The key never reaches the browser.

---

## 20. Delivery plan

| Milestone | Scope | Done when |
|---|---|---|
| M0 Foundation | Monorepo scaffold, tooling, CI, health endpoint, empty map page | CI green; `make dev` runs |
| M1 Domain | `rules`, `recommend`, `eta` (HOS), `checkpoints`, `geo`, `heatmap` grid with full unit tests | Domain coverage ≥ 95% |
| M2 Providers + `/plan` | Photon (+ Open-Meteo geocoding fallback), Valhalla (+ alternates), OSRM for long trips and fallback, Open-Meteo batching, cache and budget, error mapping, `/geocode` `/plan` `/heatmap` | Done: 322 tests, 97% coverage; live smoke runs in §7.1 |
| M3 Planner UI | Form, autocomplete, route cards, recommendation banner, checkpoint table | Done: full flow checked live against the real providers; 40 web tests |
| M4 Map | Routes, risk segments, checkpoints, popups, stops, selection sync, style switcher | Done: FR-7 and FR-9 checked live on all five styles; 56 web tests |
| M5 Heatmap + slider | `/heatmap`, GPU interpolation, playback, truck marker | Done: 0 requests on slider move (checked live); 0.5 ms per slider step; 87 web tests |
| M6 Hardening | Edge cases (§13), accessibility pass, loading and error states, performance budgets checked | Done: §7.1 measured (JS budget revised); axe clean; 103 web tests |
| M6b Worldwide | Worldwide places, nearby-first search, My location, pick on map, draggable pins, US/EU driving rules, no-road and truck-access handling, km/kg display (D-11 revised, D-22, D-23) | Done: live trips in the US, Europe and India; ocean crossings refused; 381 API and 120 web tests |
| M7 Ship | Docker, Render deploy, README, decision records, Loom script | Image built and checked locally (health probes, HTTPS redirect, Brotli assets, a live plan); README, 24 decision records and the Loom script written; repo public. Left: the first Render deploy and the recording |
| M8 (optional) | AI briefing (§19) | Feature-flagged; tests for the fallback |

---

## 21. Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Public Valhalla server slow or down during review | Medium | High | OSRM fallback; route cache; configurable URL (can self-host Valhalla in Docker) |
| Open-Meteo per-minute limit reached during a demo (600 locations/min) | Medium | High | Cell rounding, batching, caching, per-plan budget, heatmap on demand, fast clear 503; optional API key |
| Photon unreachable from the host | High (seen several times) | Medium | Geoapify (optional free key) asked first for streets, then Photon, then Open-Meteo for cities, with circuit breakers; the input says when only cities were searched; suggestions picked in the UI skip server-side geocoding |
| Render cold start makes a bad first impression | High | Medium | Warm up before sharing; noted in the README |
| Alternates too similar or odd-looking on short trips | Medium | Medium | Overlap and 1.5× time filters; snapping to major roads; honest warning when fewer than 3 |
| Reviewer disagrees with an interpretation in §5 | Medium | Medium | Every interpretation is written down with its reason (§22); the thresholds are one constants module and easy to change |
| Heatmap looks blotchy on very long trips (coarse lattice) | Medium | Low | Adaptive step; zoom-scaled radius; node cap tunable |

---

## 22. Decision log

Each decision has its own record, with context and consequences, in [`docs/decisions`](decisions/README.md).

| ID | Decision | Reason |
|---|---|---|
| D-1 | Django + DRF, React + Vite (not FastAPI or Next.js) | Required by the brief; the map renders entirely in the browser |
| D-2 | MapLibre GL + OpenFreeMap; Positron by default, 5 styles available | Free, GPU-rendered, native heatmap, no key needed |
| D-3 | Valhalla truck routing, with OSRM fallback | Weight-aware truck routes, native alternates, no key needed |
| D-4 | Open-Meteo for weather, with batched requests and 0.05° cells | No key, hourly data, multiple locations per call |
| D-5 | Classify sustained wind; display gusts | The brief gives one wind threshold table; sustained wind is the standard measure. Gusts are shown for the driver's judgment. |
| D-6 | Add "fewest No Travel miles" as rule 0 of the ranking | Otherwise a route with No Travel segments could beat a route with only Severe ones |
| D-7 | Compare average risk at displayed precision (0.01) | An invisible difference must not outweigh travel time; the user can verify the ranking |
| D-8 | Fail the plan if any checkpoint lacks weather | Never declare a route safe on partial data |
| D-9 | HOS-aware ETAs (11 h / 8 h / 30 min / 10 h) | Without them, ETAs on long trips are off by many hours, so we'd sample the wrong forecast |
| D-10 | Slider hour 0 = departure time, with a moving truck marker | Ties the heatmap to the driver's own timeline |
| D-11 | Worldwide (revised; was "contiguous US only") | The brief sets no area. The first version limited trips to the contiguous US because the HOS rules and units were American; in review that read as an arbitrary wall for any user outside it. Every provider is worldwide, so the limit was ours alone. Now rest rules follow the origin's region (§6.3), the brief's thresholds stay as written in their own units, and the display can be metric (D-23). |
| D-12 | No database, no Celery, no authentication | Nothing needs saving or running in the background; avoids empty, unused infrastructure |
| D-13 | Stateless heatmap endpoint (client sends grid nodes back) | No shared server state needed across workers; validated and bounded |
| D-14 | Lower-bound-inclusive intervals; strict `>` only where the brief says so | Resolves the overlapping boundaries in the brief's table |
| D-15 | Classify values after rounding to the displayed precision | What the user sees always matches the label |
| D-16 | Apply the load rules as written, even though physics suggests the opposite | Fidelity to the brief; the discrepancy is documented as domain insight |
| D-17 | Trips over 930 mi (straight line) use OSRM, flagged `truck_aware: false` | The public Valhalla server caps trips at 1,500 km; honest labelling beats a silent failure. Self-hosted Valhalla removes the cap via `VALHALLA_URL`. |
| D-18 | Refuse plans over the weather budget with `INTERVAL_TOO_FINE` instead of coarsening silently | The user chose the spacing; changing it behind their back would misstate the analysis |
| D-19 | Geocoding tries Geoapify (optional key), Photon, then Open-Meteo, with circuit breakers (revised) | Photon was unreachable during development and again before shipping; the breakers turn a dead provider into one short delay per 5 minutes. Open-Meteo knows only cities, so streets ("MG Road") vanished during outages; a free Geoapify key keeps them, and without one the input says street search is down |
| D-20 | A 429 without a short `Retry-After` fails at once with `503 UPSTREAM_RATE_LIMITED` | Per-minute quotas don't reset in seconds; retrying only spends more quota and delays the answer |
| D-21 | Animate the heatmap by cross-fading one layer per hour, not by interpolating `heatmap-weight` | A data-driven weight change makes MapLibre lay the tiles out again in its worker on every slider move (one frame late at best); opacity is a uniform, applied in the same frame. 49 layers of ≤ 200 points are laid out once, and hidden ones cost nothing |
| D-22 | Trip places live in a shared draft, editable from the form and the map | Ride-hailing apps set places by search, current location, a tap or a drag; all four must agree, so neither the form nor the map can own them |
| D-23 | Imperial units on the wire; metric is display only | The brief's rules are in mph, in/hr and lb; converting at the edge keeps one source of truth and lets every threshold be checked in its own unit |
| D-24 | Phones get a form screen, then a map screen with a pull-up sheet | A map squeezed above a form leaves both too small; one task per screen, as in ride-hailing and maps apps, with the results a swipe (or tap) away and the back button behaving as expected |

---

## 23. Glossary

| Term | Meaning |
|---|---|
| **Checkpoint** | A point every N miles along a route where weather is sampled at the truck's ETA |
| **Coverage** | The stretch of route a checkpoint represents (half the distance to each neighbor) |
| **Corridor** | The band within R miles of any route, where the heatmap is computed |
| **ETA** | Estimated time of arrival at a point, including HOS stops |
| **HOS** | Hours of Service: US federal limits on driver duty and driving time |
| **Tare** | The weight of the empty truck and trailer |
| **Verdict** | Overall safety label of the recommended route: CLEAR, CAUTION, SEVERE or NO_SAFE_ROUTE |
