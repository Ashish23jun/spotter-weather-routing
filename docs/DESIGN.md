# Weather-Aware Truck Routing: System Design

|                |                                                                                     |
| -------------- | ----------------------------------------------------------------------------------- |
| **What**       | A web app that recommends the safest of three truck routes by weather, load and time |
| **Stack**      | React 19 + Vite + TypeScript · Django 5.2 + DRF · MapLibre GL · OpenFreeMap          |
| **Status**     | Built and deployed ([live demo](https://spotter-weather-routing-p0hk.onrender.com))  |
| **Version**    | 2.0 (2026-12-10)                                                                    |

**How to read this document.** Start with §1 (the whole system in one picture) and §8 (the
architecture). §5 and §6 are the logic that decides every result: the risk rules and the
algorithms. Everything else is reference. Diagrams are [Mermaid](https://mermaid.js.org), which
GitHub draws in place.

## Contents

1. [Overview](#1-overview)
2. [Goals and non-goals](#2-goals-and-non-goals)
3. [Users and the main flow](#3-users-and-the-main-flow)
4. [Functional requirements](#4-functional-requirements)
5. [Business rules (authoritative)](#5-business-rules-authoritative)
6. [Algorithms](#6-algorithms)
7. [Non-functional requirements](#7-non-functional-requirements)
8. [Architecture](#8-architecture)
9. [External providers](#9-external-providers)
10. [API contract](#10-api-contract)
11. [Backend design and patterns](#11-backend-design-and-patterns)
12. [Frontend design](#12-frontend-design)
13. [Validation and edge cases](#13-validation-and-edge-cases)
14. [Security](#14-security)
15. [Testing strategy](#15-testing-strategy)
16. [Code quality and tooling](#16-code-quality-and-tooling)
17. [Repository structure](#17-repository-structure)
18. [Deployment](#18-deployment)
19. [Future work](#19-future-work)
20. [Build history](#20-build-history)
21. [Risks](#21-risks)
22. [Decision log](#22-decision-log)
23. [Glossary](#23-glossary)

---

## 1. Overview

A truck driver enters a trip: origin, destination, departure time and load weight. The app
finds **three truck routes**, works out **when the truck will be at each point** along them
(including legally required rest stops), reads the **hourly forecast for that place at that
time**, scores the risk with the brief's rules, and **recommends one route with a reason the
driver can check**. A map shows everything, with a timeline that moves the truck and plays a
48-hour weather heatmap along the corridor.

```mermaid
---
config:
  look: handDrawn
  theme: neutral
---
flowchart LR
    driver(["Driver"]) -->|"origin, destination,<br/>departure, load"| app["Weather-Aware<br/>Truck Routing"]
    app -->|"3 routes"| valhalla[("Valhalla / OSRM<br/>routing")]
    app -->|"hourly forecast<br/>at each ETA"| meteo[("Open-Meteo<br/>weather")]
    app -->|"place search"| geo[("Geoapify / Photon<br/>geocoding")]
    app -->|"recommended route + reason,<br/>risk map, 48 h heatmap"| driver
```

**The idea in one line:** the risk of a route is the weather **the truck will drive into**, not
the weather now. Everything in §6 exists to get that time right.

**How the brief maps onto the system:**

| Brief requirement                                         | Where it lives                                             |
| --------------------------------------------------------- | ---------------------------------------------------------- |
| Origin, destination, departure, load                      | Trip form (§12.1), validated by the API (§13)              |
| 3 route options from a routing API                        | `routing` module: Valhalla, alternates, fallback (§6.6)    |
| Weather every 10 / 25 / 50 mi at the truck's ETA          | Checkpoints (§6.2), ETAs with rest stops (§6.3), §6.4      |
| Risk from the risk and load rules                         | `risk/rules.py`, written out in §5                         |
| Recommend by Severe miles, High miles, avg risk, time     | `risk/recommend.py` (§6.5)                                 |
| Routes, checkpoints, levels, ETAs, summaries on a map     | Map and route cards (§12)                                  |
| Corridor heatmap with a 0–48 h slider                     | `/heatmap` (§6.7, §10.3) and the timeline (§12.3)          |

**How the assessment is scored, and what each part meant for the design:**

| Weight | Area                                        | Design response                                                                  |
| ------ | ------------------------------------------- | -------------------------------------------------------------------------------- |
| 40%    | Routes, weather, risk and recommendation    | Deterministic rules, every ambiguity settled in writing (§5), every boundary tested |
| 40%    | UI, map and heatmap smoothness              | GPU map; the slider never touches the network; overlays change by paint properties |
| 15%    | Code quality                                | Pure domain core, thin views, typed contract, strict lint and types, CI           |
| 5%     | Documentation and walkthrough               | README, this document, the Loom walkthrough                                      |

> The brief says _"Prioritize correctness and clarity over extra features."_ Every feature here
> is either required or makes a required output more correct.

---

## 2. Goals and non-goals

**Goals**

- **G1.** Return 3 distinct truck routes and recommend one, with a reason a driver can check.
- **G2.** Score each point by the forecast **at the time the truck will be there**.
- **G3.** Make the map, checkpoints and the 0–48 h heatmap feel instant.
- **G4.** Zero setup: no API keys to clone, run or host. One optional free key (Geoapify) makes
  street search faster and keeps it working while Photon is down.
- **G5.** Every number on screen can be traced to a written rule.

**Non-goals**

- Building a routing engine, or storing map, road or weather data.
- Accounts, saved trips, fleet or dispatch workflows.
- Live traffic, closures, bridge clearances, hazmat routing.
- Fuel stops and the full Hours of Service rule set (weekly cycle, sleeper-berth split); see §6.3.
- Native mobile apps (the web app works on phones, §12.2).
- Country-specific trucking law beyond US and EU driving-time rules (§6.3).

---

## 3. Users and the main flow

**Primary user:** a truck driver or dispatcher planning one trip before departure.

```mermaid
---
config:
  look: handDrawn
  theme: neutral
---
flowchart TB
    a["Enter trip<br/>(type, My location,<br/>tap or drag a pin)"] --> b["Plan routes"]
    b --> c["Read the verdict<br/>and the reason"]
    c --> d["Compare route cards<br/>(miles per risk level)"]
    d --> e["Open checkpoints<br/>(weather at the ETA)"]
    e --> f["Scrub the timeline:<br/>truck + heatmap"]
    f --> g{"Safe?"}
    g -->|yes| h(["Drive the<br/>recommended route"])
    g -->|no| i(["Delay: watch the<br/>next 48 hours"])
```

| ID   | As a…  | I want to…                                                      | So that…                                   |
| ---- | ------ | --------------------------------------------------------------- | ------------------------------------------ |
| US-1 | driver | enter origin, destination, departure time and load              | I get routes for my actual trip            |
| US-2 | driver | see 3 routes on a map with distance, time and ETA               | I can compare them                         |
| US-3 | driver | see which route is recommended **and why**                      | I can trust the recommendation             |
| US-4 | driver | see weather and risk at each checkpoint when I'll be there      | I know where and when trouble is           |
| US-5 | driver | scrub through the next 48 hours along the corridor              | I see storms move relative to my truck     |
| US-6 | driver | be told clearly when **no** route is safe                       | I can delay instead of driving into danger |
| US-7 | driver | choose how often weather is sampled (10, 25 or 50 mi)           | I can trade detail for speed               |

---

## 4. Functional requirements

Each requirement has acceptance criteria (**AC**) that the tests check.

**FR-1 Trip input.** Origin and destination (autocomplete), departure date and time (local,
default the next half hour), load in lb (or kg in metric display; always sent in lb), interval of
10, 25 or 50 mi (default 25; shown as 16, 40 or 80 km in metric). Places can be anywhere and are
set four ways, as in a ride-hailing app: typed (nearby suggestions first), **My location**, **On
map** (tap), or by **dragging** a pin, which re-plans from there.
_AC:_ free text works without picking a suggestion (the server geocodes it); invalid input is
explained next to its field, never silently corrected; a blocked location leaves every other way
open.

**FR-2 Three routes.** Ask the router for a main route plus 2 alternates; if fewer come back,
force extra candidates through a waypoint (§6.6).
_AC:_ every pair overlaps by less than 85%; none takes more than 1.5× the fastest; if 3 such
routes don't exist, return fewer with a warning, never duplicates.

**FR-3 Checkpoints and ETAs.** A checkpoint every N miles, plus the origin and destination, each
with an ETA that includes rest stops (§6.3).
_AC:_ ETAs increase along the route; the last equals the route's arrival.

**FR-4 Weather at the ETA.** Each checkpoint reads the hourly forecast at its ETA (§6.4).
_AC:_ each shows sustained wind, gusts, rain, snow, temperature and conditions.

**FR-5 Risk.** Exactly §5: a level per condition, then the load rules, then the worst wins.
_AC:_ each checkpoint shows its level **and the rule that set it** ("Wind 47.0 mph with
35,000 lb load → No Travel (load rule)").

**FR-6 Recommendation.** Rank by §6.5.
_AC:_ exactly one route recommended; the reason names the first criterion that separated it from
the runner-up; any No Travel miles on it give the verdict `NO_SAFE_ROUTE` and a prominent warning.

**FR-7 Map.** All routes, the selected one coloured by risk; route letters; checkpoints coloured
by risk with popup and tooltip; rest-stop markers; origin and destination pins. Route cards show
distance, drive time, total time, ETA, miles per risk level, average risk and the worst checkpoint.
_AC:_ selecting a card highlights its route, and clicking a route selects its card.

**FR-8 Heatmap and timeline.** A heatmap of risk in a band around all routes. The slider runs
from departure for 48 h, or to the selected truck's arrival when later, in 15-minute steps, with
play/pause. The bar marks the arrival ("Arrive"); playback stops there, and "Watch the next 48
hours" plays through. Past 48 h the heatmap hides and says so. A truck marker shows where the
selected route's truck is at the slider time.
_AC:_ moving the slider makes **no** network request and redraws within one frame.

**FR-9 Map styles.** Five OpenFreeMap styles: Positron (default), Bright, Liberty, Dark, Fiord.
Every label is in **one language** (the browser's, then English, then a Latin transliteration,
then the local name), so a trip across borders doesn't change script per country
(`lib/mapLabels.ts`).
_AC:_ switching style keeps overlays and the slider position and makes no API call.

---

## 5. Business rules (authoritative)

This section is the single source of truth for risk. `modules/risk/rules.py` implements it one
to one, and every row has a unit test.

```mermaid
---
config:
  look: handDrawn
  theme: neutral
---
flowchart LR
    wx["Forecast at the ETA<br/>wind, rain, snow"] --> round["Round to what<br/>is displayed<br/>(§5.2)"]
    round --> w["Wind level<br/>(thresholds)"]
    round --> r["Rain level"]
    round --> s["Snow level"]
    w --> load{"Load rules<br/>(§5.3)"}
    load --> max(["Checkpoint level =<br/>worst of the three<br/>(§5.4)"])
    r --> max
    s --> max
```

### 5.1 Risk levels

| Level | Name      | Score |
| ----- | --------- | ----- |
| 0     | Low       | 0     |
| 1     | Moderate  | 1     |
| 2     | High      | 2     |
| 3     | Severe    | 3     |
| 4     | No Travel | 4     |

### 5.2 Condition thresholds

The brief's table overlaps at its edges (0.25 in/hr is in both Moderate and High). Intervals
**include their lower bound and exclude their upper**, except where the brief says strictly
greater (`>`).

| Condition (unit)     | Low      | Moderate         | High             | Severe            | No Travel    |
| -------------------- | -------- | ---------------- | ---------------- | ----------------- | ------------ |
| Sustained wind (mph) | w < 25   | 25 ≤ w < 35      | 35 ≤ w < 45      | 45 ≤ w < 55       | **w ≥ 55**   |
| Rain rate (in/hr)    | r < 0.10 | 0.10 ≤ r < 0.25  | 0.25 ≤ r < 0.50  | 0.50 ≤ r ≤ 1.00   | **r > 1.00** |
| Snow rate (in/hr)    | s < 0.5  | 0.5 ≤ s < 1.0    | 1.0 ≤ s < 2.0    | 2.0 ≤ s ≤ 3.0     | **s > 3.0**  |

**Classify what is displayed.** Values are rounded to the precision shown before they are
classified: wind to 0.1 mph, rain and snow to 0.01 in/hr. The UI can never show "35.0 mph" next
to a Moderate label.

- _Rain rate_ = Open-Meteo `rain + showers` over the hour, in inches.
- _Snow rate_ = `snowfall` over the hour, in inches.
- _Wind_ = sustained 10 m wind. Gusts are shown but not classified (D-5).

### 5.3 Load rules

`L` is the load in lb (cargo, not gross weight). The rules change only the **wind** level, after
§5.2:

| Wind        | Load       | Wind level becomes |
| ----------- | ---------- | ------------------ |
| w ≥ 55      | any        | No Travel          |
| 45 ≤ w < 55 | L > 30,000 | No Travel          |
| 35 ≤ w < 45 | L > 40,000 | Severe             |
| otherwise   | —          | unchanged          |

Boundaries are strict as written: **exactly** 30,000 lb in 45–54 mph stays Severe, and
**exactly** 40,000 lb in 35–44 mph stays High.

> **Domain note.** In real crosswinds, _empty or light_ trailers are the most likely to blow
> over; the brief raises the risk for _heavy_ loads. The app applies the brief as written (D-16).

### 5.4 Checkpoint risk

```
checkpoint_level = max(wind_level_after_load_rules, rain_level, snow_level)
```

The response lists every factor and which one dominated.

### 5.5 Continuous risk index (heatmap only)

The heatmap needs a smooth value, not five steps. Each condition maps piecewise-linearly through
its thresholds (wind: `0→0, 25→1, 35→2, 45→3, 55→4`; rain and snow alike), then:

```
index = clamp(max(wind_i, rain_i, snow_i), level, level + 0.99)
```

So `floor(index) == checkpoint_level` always: the heatmap colours agree with the discrete level,
including when a load rule raises the wind.

---

## 6. Algorithms

One plan runs this pipeline. Each box is a pure function except the two provider calls.

```mermaid
---
config:
  look: handDrawn
  theme: neutral
---
flowchart TD
    req(["POST /plan"]) --> geo["Resolve places<br/>(geocode in parallel if typed)"]
    geo --> routes[("Get 3 routes<br/>Valhalla → OSRM, §6.6")]
    routes --> prep["Prepare each route<br/>miles + driving time per vertex,<br/>simplified line (§6.1)"]
    prep --> cps["Checkpoints every N mi<br/>with coverage (§6.2)"]
    cps --> eta["ETAs with rest stops<br/>(HOS, §6.3)"]
    eta --> wx[("Forecast cells, batched<br/>Open-Meteo, §6.4")]
    wx --> risk["Weather at each ETA →<br/>risk level (§5)"]
    risk --> metrics["Per route: miles per level,<br/>average risk, worst point"]
    metrics --> rank["Rank + verdict + reason<br/>(§6.5)"]
    rank --> grid["Heatmap lattice nodes<br/>(§6.7)"]
    grid --> res(["Plan response"])
```

### 6.1 Truck speed and driving time

- Valhalla's `truck` costing returns time per manoeuvre at truck speeds, capped at **65 mph**
  (`top_speed` 105 km/h).
- Gross weight sent to the router = load + **35,000 lb tare** (tractor with a 53′ trailer), in
  metric tons, so weight-restricted roads are avoided.
- Within a manoeuvre, time is spread over its shape points by distance, giving cumulative
  driving seconds at every vertex. OSRM supplies per-segment durations, with the same 65 mph cap.
- A route is "prepared" once (`trips/service.py: _prepare`): per-vertex miles and driving time,
  plus the simplified line for the map. The result is memoised per route (§7.1).

### 6.2 Checkpoint sampling

1. Cumulative miles along the full-resolution route (haversine).
2. Checkpoints at `0, N, 2N, …` while below the length `D`, then the destination at `D`; a last
   regular checkpoint within 0.1 mi of `D` is replaced by it.
3. Position and driving time are interpolated linearly between the surrounding vertices.
4. **Coverage:** checkpoint _i_ covers from halfway back to the previous one to halfway forward
   to the next, clipped to `[0, D]`. Coverages add up to exactly `D`, so "miles per risk level"
   always adds up to the route length.

```
mile:      0 ─────── 25 ─────── 50 ─────── 75 ───── 92 (destination)
coverage:  [0, 12.5] [12.5, 37.5] [37.5, 62.5] [62.5, 83.5] [83.5, 92]
```

### 6.3 Hours of Service (HOS) model

Without rest stops a 2,000-mile ETA is off by more than 20 hours, and the wrong forecast is read
(D-9). Rules come from **where the trip starts** (`trips/regions.py`; the response's
`driving_rules` says which):

| Region (by origin)                                   | Driving per shift | Break             | Rest | Legal gross weight |
| ---------------------------------------------------- | ----------------- | ----------------- | ---- | ------------------ |
| **US** (FMCSA; also Canada, Mexico, North America)   | 11 h              | 30 min after 8 h  | 10 h | 80,000 lb          |
| **EU** (Reg. 561/2006, AETR across the rest of Europe) | 9 h             | 45 min after 4.5 h | 11 h | 40 t (88,185 lb)   |
| **Elsewhere**                                        | US rules, with a `RULES_ASSUMED` note | | | not checked       |

```mermaid
---
config:
  look: handDrawn
  theme: neutral
---
flowchart LR
    d1["Drive 8 h"] --> b1(["Break<br/>30 min"]) --> d2["Drive 3 h"] --> r1(["Rest<br/>10 h"]) --> d3["Next shift"]
```

Driving seconds `d` → elapsed seconds since departure (US values; the EU uses 9 h, 4.5 h, 0.75 h,
11 h):

```
SHIFT = 11h, BREAK_AT = 8h, BREAK = 0.5h, REST = 10h
k = 0 if d == 0 else ceil(d / SHIFT) - 1     # completed shifts before this point
r = d - k * SHIFT                             # driving within the current shift, in (0, SHIFT]
elapsed = k * (SHIFT + BREAK + REST) + r + (BREAK if r > BREAK_AT else 0)
```

- The driver starts fresh. Stops are emitted at `8h + k·11h` (break) and `11h + k·11h` (rest).
- Not modelled, because they cannot bind here: the 14 h window (on-duty time is only driving and
  breaks), the 70 h/8-day cycle (trips are capped at 3,500 mi, about 58 h of driving), and the
  EU's 10 h days and reduced rests (the standard day is never longer than the law allows).
- On by default; `apply_hos=false` (two drivers, for example) turns it off.

### 6.4 Sampling the forecast at the ETA

Open-Meteo returns hourly values in UTC.

| Quantity                       | Rule                                                                 |
| ------------------------------ | -------------------------------------------------------------------- |
| Wind, gusts (instantaneous)    | Linear interpolation between the two hours around the ETA            |
| Rain, snow (total of the preceding hour) | The bucket containing the ETA: the value at `ceil_to_hour(eta)` |
| Temperature, weather code      | Nearest hour                                                         |

**Cells:** checkpoint coordinates snap to a 0.05° grid (about 5 km, near the models' resolution).
Checkpoints in one cell share one forecast, which removes duplicates where routes overlap and
keeps upstream calls low.

### 6.5 Route recommendation

Routes sort by this key, smallest first. Each step only breaks ties left by the one before it.

```mermaid
---
config:
  look: handDrawn
  theme: neutral
---
flowchart TB
    n0["0. No Travel miles<br/>(added, D-6)"] -->|tie| n1["1. Severe miles"]
    n1 -->|tie| n2["2. High miles"]
    n2 -->|tie| n3["3. Average risk<br/>at 0.01 (D-7)"]
    n3 -->|tie| n4["4. Total time<br/>incl. rest stops"]
    n4 -->|tie| n5["5. Distance,<br/>then route id"]
```

| #   | Criterion                         | Compared at                  |
| --- | --------------------------------- | ---------------------------- |
| 0   | No Travel miles _(added, D-6)_    | 0.1 mi                       |
| 1   | Severe miles                      | 0.1 mi                       |
| 2   | High miles                        | 0.1 mi                       |
| 3   | Average risk, distance-weighted   | 0.01 (the displayed figure)  |
| 4   | Total travel time, with HOS       | 1 s                          |
| 5   | Distance, then route id           | deterministic tie-break      |

- **Average risk** = `Σ(levelᵢ × coverage_milesᵢ) / D`, so more checkpoints can't make a route
  look better.
- **Displayed precision:** a difference too small to show (0.512 vs 0.514) must not outweigh
  hours of driving; ties at the shown precision fall through, so the user can check the ranking
  from the numbers on screen.
- **Reason:** the first criterion where the winner and runner-up differ ("0 Severe miles vs 42.5
  on Route B").
- **Verdict** of the recommended route: `NO_SAFE_ROUTE` if No Travel miles > 0, else `SEVERE` if
  Severe miles > 0, else `CAUTION` if High miles > 0, else `CLEAR`.

### 6.6 Guaranteeing 3 routes

```mermaid
---
config:
  look: handDrawn
  theme: neutral
---
flowchart TD
    a["Valhalla: main route + 2 alternates"] --> b{"3 distinct<br/>routes?"}
    b -->|yes| done(["Return 3"])
    b -->|no| f{"Attempts left?<br/>(4 at most)"}
    f -->|yes| c["Via point: route midpoint offset<br/>±15%, then ±25% of the span,<br/>snapped to a primary road"]
    f -->|no| fewer(["Return what exists<br/>+ FEWER_ROUTES warning"])
    c --> d["Route through it"]
    d --> e{"Overlap below 85% with every<br/>kept route, time ≤ 1.5× fastest?"}
    e -->|yes| keep["Keep it"] --> b
    e -->|no| drop["Drop it"] --> b
```

- **Overlap** = the share of 1-mile samples on route A within 0.3 mi of route B, taking the larger
  of A→B and B→A.
- At most 2 requests in parallel, to stay within fair use of the public server.

### 6.7 Heatmap grid

- **Corridor:** all points within `R = max(30 mi, 1.5 × step)` of any route.
- **Lattice:** a global grid; the step is the smallest of `{0.1, 0.2, 0.25, 0.5, 0.75, 1, 1.5, 2}°`
  giving **≤ 200 nodes** (`HEATMAP_MAX_NODES`, set by the weather budget, §7.3). Nodes are never
  truncated (that would blank part of the corridor); past 2° the plan says the heatmap is
  unavailable. A global lattice means repeated searches hit the cache.
- **Hours:** departure rounded down to the hour, then `+0…+48 h` (49 values per node), each the
  continuous index of §5.5 for the request's load.
- **Building it:** sample each route every `d = min(R, s miles) / 2` and mark the nodes within
  `R + d/2` of a sample. Every route point is within `d/2` of a sample, so no node within `R` is
  missed, and no geometry library is needed.

---

## 7. Non-functional requirements

### 7.1 Performance budgets

| Metric                                         | Budget                          | Measured                                                                          |
| ---------------------------------------------- | ------------------------------- | --------------------------------------------------------------------------------- |
| `POST /plan`, 1,000 mi, 25 mi, cold caches     | p50 ≤ 4 s, p95 ≤ 8 s            | 2.3–4.0 s on a laptop (Minneapolis → Dallas 3.1 s); 7.7 s on Render's free tier   |
| `POST /plan`, warm caches                      | p50 ≤ 1 s                       | 40–80 ms on a laptop; 1.1–1.6 s on Render's free tier                             |
| `POST /heatmap`, cold                          | p50 ≤ 3 s                       | 0.6–0.7 s                                                                         |
| Slider move or playback                        | 0 requests; ≥ 55 fps            | 0 requests; 0.5 ms main-thread work per step (p95 2.1 ms)                         |
| Route or style switch                          | < 100 ms, no refetch            | route 23 ms median, style 29 ms; 0 requests                                       |
| `/plan` response size                          | ≤ 400 KB gzipped                | 37–44 KB                                                                          |
| Upstream calls per cold plan                   | ≤ 10                            | 2–3 (Valhalla); 7 (OSRM: 5 routing + 2 weather)                                   |
| JS on first paint (Brotli)                     | ≤ 100 KB                        | 76 KB + 3 KB CSS; first contentful paint 184 ms                                   |
| Map code, lazy-loaded (Brotli)                 | MapLibre + ≤ 25 KB of ours      | MapLibre 244 KB + worker 122 KB + ours 9 KB                                       |

**Where a cold plan's time goes** (Chicago → Denver): the public Valhalla server 3–5.6 s, the
weather fetch 1.1–1.4 s, our own work about 80 ms on a laptop. Render's free tier has a tenth of
a CPU, which makes our part about 20× longer, so it was optimised (with identical results):

- **Simplification** (Douglas–Peucker, ~30 m) runs on squared distances with no function calls
  in its inner loop; segment lengths are one inlined pass.
- **Points pickle as their constructor call**, halving the cost of reading cached routes.
- **Each route is prepared once** (`_prepare`, an LRU of the 9 latest routes per worker, keyed
  by the route itself), so re-planning a trip with a new departure, interval or rest setting
  skips the per-vertex work entirely. A changed route is a different key, so it is never stale.

**Front end:** the map is lazy-loaded (`React.lazy`) so the planner works while MapLibre
arrives; the build is pre-compressed (`.br`, `.gz`) and served by WhiteNoise with hashed files
`immutable` and the HTML shell `no-cache`.

### 7.2 Reliability

Every provider sits behind a fallback, and every call has a timeout:

```mermaid
---
config:
  look: handDrawn
  theme: neutral
---
flowchart TB
    subgraph rt["Routing"]
        direction TB
        v["Valhalla truck"] -->|"down, or span > 930 mi"| o["OSRM car network<br/>(flagged on the plan)"]
    end
    subgraph sr["Search"]
        direction TB
        ga["Geoapify<br/>(if keyed)"] -->|fails| ph["Photon"] -->|fails| om["Open-Meteo<br/>(cities only,<br/>limited: true)"]
    end
    subgraph nm2["Naming a point"]
        direction TB
        p2["Photon"] -->|fails| nm["Nominatim<br/>(1 req/s)"] -->|fails| co["Coordinates"]
    end
    subgraph wt["Weather"]
        direction TB
        w["Open-Meteo"] -->|"5xx"| rt2["Retry 3×<br/>after 1, 2, 4 s"]
        rt2 -->|"still failing"| fail(["502: plan refused,<br/>never partial (D-8)"])
    end
```

- **Timeouts:** routing 15 s, weather 10 s, geocoding 5 s (Photon 2.5 s, Geoapify 3 s).
- **Retries:** connection errors and 5xx retry up to 2 times with exponential backoff and jitter
  (about 0.3 s, 0.6 s). **Weather** retries 3 times, about 1, 2 and 4 s apart: a plan needs every
  forecast and isn't per keystroke, and Open-Meteo has been seen answering 503 for a few seconds.
- **429 fails fast:** free tiers limit per minute, so a retry only burns quota. A 429 is retried
  only when `Retry-After` ≤ 2 s; otherwise the API answers at once with `503
  UPSTREAM_RATE_LIMITED` and `Retry-After` (D-20).
- **Routing limits:** public Valhalla refuses straight-line spans over 1,500 km (932 mi): those
  trips go to OSRM with `NO_TRUCK_PROFILE`. A Valhalla failure falls back with
  `PROVIDER_FALLBACK` (D-17).
- **Truck access near the ends:** Valhalla refuses points inside truck-restricted city centres
  (error 442). It is asked again with a 1 km snapping radius; failing that, OSRM with
  `NO_TRUCK_ROUTE`.
- **No road between the places:** OSRM snaps to the nearest road anywhere (New York from London
  "routes" to Portugal). A point moved more than 5 km to reach a road means `NO_ROUTE`.
- **Circuit breakers** on every geocoder except the last: a failure skips it for 5 minutes, so a
  dead provider costs one timeout per window, not one per keystroke. Once one street search has
  answered, the next is skipped (it would only spend Geoapify's 3,000 a day). When no street
  search could answer, `/geocode` says `limited: true` and the input explains it (D-19).
- **Naming never blocks:** a picked point is usable at once by its coordinates; the name replaces
  them when it arrives.
- **Weather is all or nothing:** any missing checkpoint fails the plan with `502
  UPSTREAM_UNAVAILABLE`. A route is never called safe on partial data (D-8).
- **Heatmap failure** leaves the routes on screen, with a retry button.

### 7.3 Caching

Cache-aside through Django's cache framework: in memory per worker by default, Redis when
`REDIS_URL` is set (shared across workers and restarts).

```mermaid
---
config:
  look: handDrawn
  theme: neutral
---
flowchart LR
    svc["Service"] -->|"1. get(key)"| cache[("Cache")]
    cache -->|"2a. hit"| svc
    svc -->|"2b. miss: call"| prov[("Provider")]
    prov --> svc
    svc -->|"3. put(key, TTL)"| cache
```

| Item                         | Key                                       | TTL                                                   |
| ---------------------------- | ----------------------------------------- | ----------------------------------------------------- |
| Geocode                      | normalised query + nearby point (1°)      | 24 h                                                  |
| Geocode, empty or limited    | same                                      | 5 min (may only mean a street search was down)        |
| Reverse geocode              | point at 4 decimals (~11 m)               | 24 h; a coordinates-only answer is not cached         |
| Routes                       | rounded ends + gross-weight bucket        | 1 h                                                   |
| Routes from the fallback     | same                                      | 5 min (back to the truck router soon after an outage) |
| Forecast                     | 0.05° cell + 6 h-aligned window           | 30 min                                                |
| Prepared route (in process)  | the route itself                          | LRU of 9 per worker                                   |

**Weather budget.** Open-Meteo's free tier counts **every location** in a request as a call: 600
a minute, 5,000 an hour, 10,000 a day (429 seen live after about 750 in a minute). So:

- A plan may use at most `WEATHER_MAX_POINTS` (350) cells. 1,000 mi at 25 mi needs about 130; at
  10 mi about 330. Past the cap: `422 INTERVAL_TOO_FINE`, naming a wider spacing (D-18).
- The heatmap is capped at 200 nodes, so a plan plus its heatmap costs about 350 calls.
- The heatmap is fetched only when switched on; `OPEN_METEO_API_KEY` lifts the limits.

### 7.4 Usability and accessibility

- Risk is never shown by colour alone: every colour has a label and the legend is always visible.
- The form, cards and slider are keyboard-operable with ARIA labels (slider: arrows 15 min,
  PageUp/PageDown 3 h).
- Times show in the user's time zone with its abbreviation; everything is UTC internally.
- The palette meets WCAG AA contrast on Positron and Dark.

### 7.5 Operability

- `GET /api/v1/health/` reports status without calling any provider (§18).
- Structured logs with a request id, per-provider timings and cache hits.
- Exact addresses are never logged: coordinates are rounded to 0.1° (`core.http.redact`), API
  keys sit in query strings that are never logged, and httpx's own URL log is off.

---

## 8. Architecture

### 8.1 System context

```mermaid
---
config:
  look: handDrawn
  theme: neutral
---
flowchart TB
    user(["Driver's browser"])
    subgraph Render["Render (one Docker container)"]
        web["React app<br/>(static files)"]
        api["Django + DRF API<br/>/api/v1/*"]
    end
    tiles[("OpenFreeMap<br/>vector tiles")]
    route[("Valhalla · OSRM")]
    wx[("Open-Meteo")]
    geo[("Geoapify · Photon ·<br/>Nominatim · Open-Meteo geo")]

    user -->|"HTML, JS, CSS"| web
    user -->|"JSON, same origin"| api
    user -->|"map tiles, direct"| tiles
    api --> route
    api --> wx
    api --> geo
```

The browser loads the app and talks to one origin; only map tiles come straight from
OpenFreeMap. The API is the only thing that talks to routing, weather and geocoding providers,
so keys never reach the browser.

### 8.2 Containers and modules

```mermaid
---
config:
  look: handDrawn
  theme: neutral
---
flowchart TB
    subgraph Browser["Browser: React + Vite + TS"]
        planner["features/planner<br/>form, cards, table"]
        map["features/map<br/>MapLibre GL (WebGL)"]
        playback["features/playback<br/>timeline, truck"]
        query["TanStack Query<br/>(server state)"]
        planner --> query
        map --> query
    end
    subgraph Django["Django + DRF"]
        views["views (thin HTTP)"]
        trips["trips.service<br/>(orchestrator)"]
        geocoding["geocoding.service"]
        routing["routing.service"]
        weather["weather.service"]
        domain["Pure domain<br/>risk.rules · risk.recommend ·<br/>trips.eta · trips.checkpoints ·<br/>trips.heatmap · shared.geo"]
        views --> trips
        trips --> geocoding
        trips --> routing
        trips --> weather
        trips --> domain
    end
    query -->|"/api/v1"| views
```

### 8.3 Request flow: plan

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant V as PlanView
    participant T as TripService
    participant G as Geocoding
    participant R as Routing
    participant W as Weather
    participant D as Pure domain
    B->>V: POST /api/v1/plan/
    V->>V: validate (serializer)
    V->>T: plan(PlanInput)
    opt typed text, no coordinates
        T->>G: resolve origin and destination (parallel)
    end
    T->>R: get_routes(origin, destination, gross weight)
    R-->>T: up to 3 routes (cached 1 h)
    T->>D: prepare routes, checkpoints, ETAs with rest stops
    T->>W: forecasts for the unique cells (batched, cached)
    W-->>T: hourly series
    T->>D: sample at ETA → classify → metrics → rank
    T->>D: heatmap lattice nodes
    T-->>V: plan
    V-->>B: 200 JSON (~40 KB gzipped)
```

### 8.4 Request flow: heatmap

```mermaid
sequenceDiagram
    participant B as Browser
    participant H as HeatmapView
    participant W as Weather
    B->>B: user switches the heatmap on
    B->>H: POST /api/v1/heatmap/ (nodes from the plan, departure, load)
    H->>H: validate nodes: on the lattice, in bounds, unique, ≤ 200
    H->>W: forecasts for the nodes (cached)
    W-->>H: hourly series
    H-->>B: 49 risk-index values per node
    Note over B: the slider then only cross-fades layers:<br/>no more requests
```

The endpoint is **stateless** (D-13): the client sends the nodes back, so no session or shared
cache is needed across workers.

### 8.5 Technology choices

| Concern         | Choice                                          | Alternatives and why not                                                        |
| --------------- | ----------------------------------------------- | ------------------------------------------------------------------------------- |
| Backend         | Django 5.2 + DRF                                | FastAPI: the brief asks for Django                                              |
| Frontend        | React 19 + Vite + TypeScript (strict)           | Next.js: no SSR or SEO need; a static build lets Django serve one origin         |
| Map             | MapLibre GL JS via `react-map-gl/maplibre`      | Leaflet (CPU, weak heatmap); Mapbox (token, proprietary); deck.gl (overkill)     |
| Base map        | OpenFreeMap vector styles                       | CARTO, MapTiler, Stadia (key or licence); self-hosted Protomaps (setup)         |
| Routing         | Valhalla `truck` (public FOSSGIS server)        | OSRM (car only: the fallback); ORS, HERE, GraphHopper truck (keys)              |
| Weather         | Open-Meteo hourly                               | NWS (US only, one point per call); Tomorrow.io, OpenWeather (keys)              |
| Geocoding       | Geoapify (optional key), Photon, Open-Meteo     | Nominatim (1 req/s, no autocomplete use): kept for naming points only           |
| API types       | drf-spectacular → OpenAPI → openapi-typescript  | Hand-written types drift                                                        |
| Persistence     | None                                            | Postgres: nothing to store (D-12)                                               |
| Background jobs | None                                            | Celery: a request takes seconds; no queue needed                                |

---

## 9. External providers

| Provider             | Use                                      | Key            | Limits                                              | Mitigation                                                                    |
| -------------------- | ---------------------------------------- | -------------- | --------------------------------------------------- | ----------------------------------------------------------------------------- |
| OpenFreeMap          | Base map tiles and styles                | No             | Free                                                | Style URL configurable                                                        |
| Valhalla (public)    | Truck routes and alternates              | No             | Fair use; straight-line span ≤ 1,500 km             | Cache, ≤ 2 parallel requests, OSRM fallback, `VALHALLA_URL` for self-hosting   |
| OSRM (public)        | Long trips and routing fallback          | No             | ~1 req/s                                            | Car network, so plans say `truck_aware: false`                                |
| Open-Meteo           | Hourly forecast                          | No             | Each location is a call: 600/min, 5k/h, 10k/day     | Cells, batching, 30 min cache, per-plan budget (§7.3); optional commercial key |
| Geoapify             | Street and address search, first if keyed | Optional, free | 3,000/day, 5/s; attribution                         | 3 s timeout + breaker, nearby bias, 24 h cache; Photon takes over on failure  |
| Photon               | Search fallback; naming points           | No             | Fair use                                            | 2.5 s timeout + breaker, 24 h cache                                           |
| Open-Meteo geocoding | Last search fallback (cities and towns)  | No             | Free                                                | Only while street searches fail; ranks "Springfield, IL" qualifiers and nearby places first |
| Nominatim            | Naming fallback                          | No             | 1 req/s, valid User-Agent                           | Requests spaced 1 s apart; 24 h cache                                         |

The search box waits 300 ms after typing stops and needs 3 characters, so a typed word is one
request, not one per key. Every provider is an adapter behind an interface (§11.2): adding, say,
HERE Truck Routing is one new file plus a setting.

---

## 10. API contract

Base path `/api/v1`, JSON in and out. Distances in miles, speeds in mph, rain and snow in in/hr,
temperature in °F (the brief's units; metric is display only, D-23). Times are ISO-8601 UTC, or
unix seconds where noted. The OpenAPI schema is at `/api/v1/schema/`, and the frontend's types
are generated from it.

| Method | Path                     | Purpose                                          |
| ------ | ------------------------ | ------------------------------------------------ |
| GET    | `/geocode/?q=&limit=`    | Place suggestions (§10.1)                        |
| GET    | `/reverse-geocode/`      | Name a point (§10.1a)                            |
| POST   | `/plan/`                 | Routes, checkpoints, risk, recommendation (§10.2) |
| POST   | `/heatmap/`              | 49 hourly risk values per lattice node (§10.3)   |
| GET    | `/health/`               | Liveness, no provider calls                      |

### 10.1 `GET /api/v1/geocode?q=<text>&limit=5`

`q` is 2–200 characters, `limit` 1–10 (default 5). Optional `lat` and `lon` rank nearby places
first (the user's location, or the map centre once zoomed in). US places read "City, ST", others
"Name, Region, Country".

```json
{ "results": [{ "label": "Dallas, TX", "lat": 32.7763, "lon": -96.7969 }], "limited": false }
```

`limited` is true when no street search could answer and only cities and towns were searched.

### 10.1a `GET /api/v1/reverse-geocode?lat=<lat>&lon=<lon>`

Names a point for "My location" and map picks. Always 200: with no name, the label is the
coordinates.

```json
{ "label": "Connaught Place, New Delhi, India", "lat": 28.6315, "lon": 77.2167 }
```

### 10.2 `POST /api/v1/plan`

Request:

```json
{
  "origin": { "text": "Chicago, IL", "lat": 41.8781, "lon": -87.6298 },
  "destination": { "text": "Denver, CO" },
  "departure": "2026-12-09T14:00:00Z",
  "load_lb": 38000,
  "interval_mi": 25,
  "apply_hos": true
}
```

A place with `lat`/`lon` is used as is; text alone is geocoded on the server.

Response (abbreviated):

```json
{
  "origin": { "label": "Chicago, Illinois, US", "lat": 41.8781, "lon": -87.6298 },
  "destination": { "label": "Denver, Colorado, US", "lat": 39.7392, "lon": -104.9903 },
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
      "geometry": [[-87.6298, 41.8781], "..."],
      "vertex_offsets_s": [0, "..."],
      "risk_segments": [{ "level": 0, "coords": [[-87.6, 41.8], "..."] }],
      "checkpoints": [
        {
          "seq": 0, "mile": 0.0, "lat": 41.8781, "lon": -87.6298,
          "eta": "2026-12-09T14:00:00Z",
          "coverage_mi": [0.0, 12.5],
          "weather": { "wind_mph": 18.4, "gust_mph": 29.0, "rain_in_hr": 0.0,
                       "snow_in_hr": 0.12, "temp_f": 27.1, "code": 71, "summary": "Slight snow" },
          "level": 0,
          "dominant": "wind",
          "factors": [{ "condition": "wind", "value": 18.4, "level": 0, "rule": "THRESHOLD" }]
        }
      ],
      "stops": [{ "type": "break", "mile": 512.3, "lat": 41.1, "lon": -98.2,
                  "start": "2026-12-09T22:00:00Z", "end": "2026-12-09T22:30:00Z" }],
      "metrics": {
        "miles_by_level": { "low": 880.2, "moderate": 74.0, "high": 50.0, "severe": 0.0, "no_travel": 0.0 },
        "avg_risk": 0.17, "max_level": 2, "worst_checkpoint_seq": 31
      },
      "rank": 1,
      "recommended": true
    }
  ],
  "recommendation": {
    "route_id": "A", "verdict": "CAUTION", "criterion": "severe_mi",
    "reason": "0 Severe miles vs 42.5 on Route B",
    "runner_up_id": "B", "winner_value": 0.0, "runner_up_value": 42.5,
    "ranking": ["A", "B", "C"]
  },
  "heatmap_grid": { "step_deg": 0.25, "nodes": [[-87.75, 41.75], "..."] },
  "warnings": []
}
```

- `via` names the route's two longest roads in a readable form: the Latin-script part of a name,
  else its number ("NH0102"; bare digits as "Road 44") (`routing/names.py`).
- `criterion` is the first rule of §6.5 that separated winner and runner-up (`no_travel_mi`,
  `severe_mi`, `high_mi`, `avg_risk`, `total_seconds`, `distance_mi`), or `only_route` /
  `identical`.
- `heatmap_grid` is `null`, with `HEATMAP_UNAVAILABLE`, only when the corridor can't fit 200
  nodes even at 2°.

**Warnings** never block a plan. Each is `{code, message, gross_lb, limit_lb}`; weight notices
carry their numbers so the app shows them in the units on screen (`planner/notices.ts`).

| Code                  | When                                                                  |
| --------------------- | --------------------------------------------------------------------- |
| `OVERWEIGHT`          | Load + tare over the legal gross weight: 80,000 lb (US), 40 t (EU)    |
| `RULES_ASSUMED`       | Trip starts outside the US and Europe: US rest rules used (§6.3)      |
| `NO_TRUCK_PROFILE`    | Longer than the truck router allows; OSRM car network used            |
| `NO_TRUCK_ROUTE`      | No truck-legal road reaches an end; OSRM car network used             |
| `PROVIDER_FALLBACK`   | Truck router failed; OSRM car network used                            |
| `FEWER_ROUTES`        | Fewer than 3 distinct routes exist                                    |
| `HEATMAP_UNAVAILABLE` | See above                                                             |

### 10.3 `POST /api/v1/heatmap`

Request: `{ "step_deg": 0.25, "nodes": [[lon, lat], …], "departure": "…", "load_lb": 38000 }`

```json
{ "start": 1765288800, "hours": 49, "step_deg": 0.25, "nodes": [[-87.75, 41.75], "…"],
  "values": [[0.12, 0.15, "… 49 values"], "… one row per node"] }
```

`nodes` echoes the validated nodes in the order of `values`, rounded to 2 decimals: about 10k
numbers, a few KB gzipped.

### 10.4 Errors

One shape for every error (`Error` in the OpenAPI schema); `VALIDATION_ERROR` adds a `fields` map.

```json
{ "error": { "code": "LOCATION_NOT_FOUND", "message": "Couldn't find “Springfeld”.", "field": "destination" } }
```

| HTTP | Code                       | When                                                               |
| ---- | -------------------------- | ------------------------------------------------------------------ |
| 400  | `VALIDATION_ERROR`         | Bad or missing fields                                              |
| 422  | `LOCATION_NOT_FOUND`       | Geocoding found nothing                                            |
| 422  | `SAME_LOCATION`            | Origin and destination within 1 mi                                 |
| 422  | `NO_ROUTE`                 | No drivable route (across a sea), or a point > 5 km from any road   |
| 422  | `TRIP_TOO_LONG`            | Route over 3,500 mi                                                |
| 422  | `INTERVAL_TOO_FINE`        | Too many forecast cells for the budget; names a wider spacing      |
| 422  | `OUTSIDE_FORECAST_HORIZON` | Arrival (or departure + 48 h for the heatmap) past the forecast    |
| 429  | `RATE_LIMITED`             | Our own per-IP limit                                               |
| 502  | `UPSTREAM_UNAVAILABLE`     | A provider failed after retries                                    |
| 503  | `UPSTREAM_RATE_LIMITED`    | A provider's free-tier limit; with `Retry-After`                   |
| 504  | `UPSTREAM_TIMEOUT`         | A provider timed out                                               |

---

## 11. Backend design and patterns

### 11.1 Layers

```mermaid
---
config:
  look: handDrawn
  theme: neutral
---
flowchart TB
    http["HTTP: views.py + serializers.py<br/>parse, validate, serialise. No logic."]
    svc["Services: service.py<br/>orchestration, caching, parallelism"]
    ports["Ports: Protocols<br/>RoutingProvider · ForecastProvider ·<br/>Geocoder · ReverseGeocoder"]
    adapters["Adapters: providers/*.py<br/>Valhalla, OSRM, Open-Meteo,<br/>Geoapify, Photon, Nominatim"]
    core["Pure domain<br/>rules · recommend · eta · checkpoints ·<br/>heatmap · geo<br/>(no I/O, no Django)"]
    http --> svc
    svc --> core
    svc --> ports
    adapters -.->|implement| ports
```

| Layer            | Contents                                              | Rule                                                 |
| ---------------- | ----------------------------------------------------- | ---------------------------------------------------- |
| `views.py`       | Parse with a serializer, call the service, serialise  | No business logic                                    |
| `serializers.py` | Request validation and response shape                 | Also the source of the OpenAPI schema                |
| `service.py`     | Orchestration, caching, parallelism                   | Reaches providers only through their protocols       |
| `providers/`     | One adapter per external API                          | Translate payloads into our dataclasses, nothing else |
| Pure domain      | `rules`, `recommend`, `eta`, `checkpoints`, `heatmap`, `geo` | No I/O, no Django imports; fully unit-testable |

### 11.2 Core types

Frozen dataclasses (immutable values): `LatLon`, `RawRoute`, `RouteTrack` (points, cumulative
miles, cumulative driving seconds), `Checkpoint`, `WeatherSample`, `RiskAssessment`,
`RouteMetrics`, `Recommendation`, `HosStop`, `Notice`.

```mermaid
---
config:
  look: handDrawn
  theme: neutral
---
classDiagram
    direction LR
    class RoutingProvider {
        <<Protocol>>
        name
        truck_aware
        routes(origin, destination, gross_weight_lb, via, alternates) list~RawRoute~
    }
    class ForecastProvider {
        <<Protocol>>
        name
        fetch(points, start_unix, end_unix) list~HourlySeries~
    }
    class Geocoder {
        <<Protocol>>
        name
        finds_addresses
        search(query, limit, near) list~Place~
    }
    RoutingProvider <|.. ValhallaProvider
    RoutingProvider <|.. OsrmProvider
    ForecastProvider <|.. OpenMeteoForecast
    Geocoder <|.. GeoapifyGeocoder
    Geocoder <|.. PhotonGeocoder
    Geocoder <|.. OpenMeteoGeocoder
    RoutingService o-- RoutingProvider : truck, car
    WeatherService o-- ForecastProvider
    GeocodingService o-- Geocoder : ordered chain
    TripService o-- RoutingService
    TripService o-- WeatherService
    TripService o-- GeocodingService
```

### 11.3 Concurrency

Views are synchronous. Fan-out (two geocodes, via-point candidates, weather chunks of ≤ 100
locations, 4 at a time) uses a bounded `ThreadPoolExecutor` and one pooled `httpx.Client` per
provider. Gunicorn runs 2 workers × 4 threads: requests mostly wait on providers, so threads do
the work.

### 11.4 Configuration

Everything comes from environment variables, documented in `.env.example`:

| Variable                                                                    | Purpose                                     |
| --------------------------------------------------------------------------- | ------------------------------------------- |
| `DJANGO_SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`                               | Standard Django                             |
| `VALHALLA_URL`, `OSRM_URL`, `OPEN_METEO_URL`, `PHOTON_URL`, `GEOAPIFY_URL`, … | Provider base URLs                        |
| `GEOAPIFY_API_KEY`                                                          | Optional free key: street search first (§7.2) |
| `OPEN_METEO_API_KEY`                                                        | Optional commercial weather tier            |
| `REDIS_URL`                                                                 | Optional shared cache                       |
| `TRUCK_TARE_LB` (35000), `TRUCK_MAX_MPH` (65)                               | Truck model                                 |
| `MAX_TRIP_MI` (3500), `HEATMAP_MAX_NODES` (200), `WEATHER_MAX_POINTS` (350) | Limits (the last two guard the budget, §7.3) |
| `RATE_LIMIT_PLAN`, `RATE_LIMIT_HEATMAP`, `RATE_LIMIT_GEOCODE`               | Per-IP limits                               |

### 11.5 Design patterns

| Pattern                                  | Where                                                               | Why                                                                      |
| ---------------------------------------- | ------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| **Layered + ports and adapters**         | Protocols in `*/types.py`, adapters in `*/providers/`               | Providers can fail, change or be swapped without touching the logic      |
| **Functional core, imperative shell**    | Pure domain modules; services do the I/O                            | The 40%-weighted logic is tested with plain inputs, no mocks             |
| **Strategy**                             | `RoutingProvider` (Valhalla or OSRM), `Geocoder` implementations     | Same call, different provider, chosen at run time                        |
| **Chain of responsibility**              | `GeocodingService` (Geoapify → Photon → Open-Meteo), reverse naming | Each provider handles the request or passes it on                        |
| **Circuit breaker**                      | `GeocodingService._try` with a 5-minute flag in the cache           | A dead provider costs one timeout per window, not one per keystroke      |
| **Retry with backoff and jitter**        | `core.http.HttpClient`                                              | Rides out short outages without stampeding                               |
| **Cache-aside**                          | `core.cache` in every service                                       | Repeat requests skip providers; works in memory or on Redis              |
| **Facade / orchestrator**                | `TripService.plan`                                                  | One entry point hides geocoding, routing, weather and the domain steps   |
| **Composition root + DI**                | `config/services.py` builds the object graph once (`@cache`)        | Wiring lives in one place; tests inject fakes                            |
| **Memoisation**                          | `_prepare` (LRU keyed by the route)                                 | Per-vertex work is done once per route                                   |
| **Value objects**                        | Frozen dataclasses                                                  | Immutable, hashable, safe across threads                                 |
| **Middleware pipeline**                  | `HealthCheckMiddleware` first, `RequestContextMiddleware`           | Cross-cutting concerns (probes, request ids) stay out of views           |
| **Single source of truth for the contract** | Serializers → OpenAPI → generated TypeScript types               | Backend and frontend can't drift; CI checks it                           |

---

## 12. Frontend design

### 12.1 Component tree

```mermaid
---
config:
  look: handDrawn
  theme: neutral
---
flowchart TB
    app["App"] --> providers["TripDraftProvider<br/>SelectionProvider<br/>PlaybackProvider"]
    providers --> panel["PlannerPanel"]
    providers --> mapPanel["MapPanel"]
    panel --> pk["TripForm (PlaceInput ×2, departure,<br/>load, interval, rest breaks)<br/>RecommendationBanner + Notices<br/>RouteCards ×3 · CheckpointTable"]
    mapPanel --> lazy["LazyMapView<br/>(error boundary + Suspense)"]
    mapPanel --> chrome["TimelineBar · StyleSwitcher<br/>phones: PhoneBar + BottomSheet"]
    lazy --> mv["MapView (react-map-gl)"]
    mv --> layers["PlanLayers · HeatmapLayers<br/>PlaceMarkers · PlanMarkers<br/>CheckpointPopup · TruckMarker<br/>Legend"]
```

Layer styles live in `features/map/layerStyle.ts`; plan → GeoJSON builders in
`features/map/geojson.ts` (pure, unit-tested).

### 12.2 State

Each kind of state has one owner, so the form, the map and the panel can never disagree:

```mermaid
---
config:
  look: handDrawn
  theme: neutral
---
flowchart TB
    subgraph ss["Server state"]
        q["TanStack Query<br/>usePlan · useHeatmap · useGeocode"]
    end
    subgraph ui["Shared UI state"]
        draft["TripDraftProvider<br/>places, pick mode, location"]
        sel["SelectionProvider<br/>route, focused checkpoint"]
        time["PlaybackProvider<br/>time context + controls context"]
        units["lib/units.ts<br/>external store (mi/lb ↔ km/kg)"]
    end
    form["Form"] --> draft
    mapc["Map"] --> draft
    draft --> q
    q --> cards["Cards / table"]
    q --> mapc
    cards <--> sel
    mapc <--> sel
    time --> slider["Slider, heatmap layers,<br/>truck (only these re-render)"]
```

- **Server state (TanStack Query):** the plan is keyed by the whole request: a changed request
  aborts the one in flight (latest wins), the same request joins it. Plans aren't retried
  automatically; transient failures show **Try again**. Suggestions: 300 ms debounce, 3
  characters, cached an hour, previous ones shown while the next load.
- **Errors:** the API's `field` puts the error on its input; editing clears it. The form checks
  the same rules as the API before sending (§13).
- **Selection (`SelectionProvider`):** a new plan selects its recommended route. A card, a route
  letter or a route line all call the same `select`. Focusing a checkpoint (map or table) opens
  its popup and highlights its row.
- **Trip draft (`TripDraftProvider`, D-22):** places are `{ text, point? }`; a point means an
  exact place, so the API skips geocoding. The map edits places too (tap, drag), so neither the
  form nor the map owns them. A dragged pin of a planned trip re-plans. The camera brings new
  points into view but never moves when all are already visible.
- **Display units (`lib/units.ts`):** a tiny external store read with `useSyncExternalStore`,
  remembered in `localStorage`; imperial by default where roads are in miles. The API stays
  imperial; metric shows the rule's own value too ("Wind 61 km/h (38.0 mph)").
- **Slider time (`PlaybackProvider`):** time and controls are **separate contexts**, so playback
  (a `requestAnimationFrame` loop, 48 h in 24 s) re-renders only the slider, the heatmap layers
  and the truck, never the map or the panel. The span runs to the selected route's arrival
  (at least 48 h); playback stops at the arrival.
- **Phone layout (≤ 800 px, D-24):** a form screen, then a full-screen map with a three-height
  bottom sheet. The map is loaded behind the form, opens only when a plan succeeds, and the back
  button returns to the form with everything kept.
- **Failure states:** the map can fail three ways (code fails to load, no WebGL, tiles fail),
  each with its own message and retry; the planner always works, since it holds every fact the
  map shows. The heatmap is fetched only when switched on, and its status shows on the switch.

### 12.3 Map performance techniques

1. **Sources are set once per plan.** Selection, hover and the slider never re-add a source or
   layer; they only change paint properties, filters or feature state.
2. **The heatmap animates by cross-fading hour layers (D-21).** Each node carries `h0…h48`. One
   heatmap layer per hour is added once, with weight `['get', 'hK']`. For slider time `t = k + f`,
   layer `k` shows at `α(1−f)/(1−αf)` and layer `k+1` above it at `αf`: together they blend
   linearly at constant opacity α. Opacity is a GPU uniform, so the frame redraws with no tile
   re-layout; animating `heatmap-weight` instead would send every frame back through MapLibre's
   worker. Measured: 0.5 ms per slider step, no network.
3. **Heatmap radius follows zoom** (3 lattice steps), and `heatmap-intensity` is set from
   MapLibre's Gaussian kernel and the corridor latitude so the density inside the corridor equals
   the node weight (a unit test sums the kernel). Past a 300 px kernel it fades out.
4. **Truck marker:** a binary search over per-vertex driving time places it; it stands still
   during breaks. One HTML marker moved with `setLngLat`.
5. **Small payloads:** geometry simplified on the server (~30 m), coordinates at 5 decimals.
6. **Style switch:** react-map-gl re-adds sources from GeoJSON in memory; no refetch, camera and
   state untouched; HTML markers never flicker.
7. **Heatmap loads separately:** routes appear as soon as `/plan` returns; the heatmap fades in
   later, under the routes.
8. **Cheap hover:** state changes only when the feature under the pointer changes, as a filter
   change. Only two layers are interactive, with an 18 px invisible hit line per route.
9. **Route labels don't overlap:** each letter sits on a stretch only its route uses.

### 12.4 Long tables

The checkpoint table isn't virtualised: the weather budget caps it at a few hundred rows, and
`content-visibility: auto` skips layout for rows off screen. Native table semantics, find in page
and screen-reader navigation keep working.

### 12.5 Accessibility

- Place inputs follow the WAI-ARIA combobox pattern; cards, interval and style are native radio
  groups.
- The risk bar has a text equivalent; risk is never shown by colour alone.
- Results announce in a polite live region; field errors use `role="alert"` and `aria-invalid`,
  and focus moves to the first invalid field (tested).
- The slider is a native range input whose spoken value gives the time and where the truck is
  ("Wed 3:15 AM, 6 h 15 min after departure. Truck A at 382 mi").
- Route letters on the map are buttons; each table row has "Show mile N on the map".
- axe-core: 0 violations live (plan view with heatmap and popup; form with errors) and in unit
  tests of the planner and every timeline state.

### 12.6 Visual language

| Level     | Colour              | Notes                                                                  |
| --------- | ------------------- | ---------------------------------------------------------------------- |
| Low       | `#16a34a` green     |                                                                        |
| Moderate  | `#eab308` yellow    |                                                                        |
| High      | `#f97316` orange    |                                                                        |
| Severe    | `#dc2626` red       |                                                                        |
| No Travel | `#7e22ce` purple    | Weather maps use purple for extreme; visible on light and dark styles  |

- Routes are identified by letters (A/B/C), not colours, so they never clash with risk colours.
- Positron is the default; Liberty and Bright draw yellow and orange roads, so overlays get a
  white casing there. No "3D" style: building extrusions mean nothing at highway zoom.
- One token set in `styles/global.css`: Inter (400/500/600/700, self-hosted); text sizes caption
  12, body-sm 14, body 16, titles 18/20/24 (11 px only for timeline ticks); spacing 2–40 px;
  radii 8/12/16. `scripts/check-design.mjs` fails lint on a size that isn't a token, the 11 px
  size outside the timeline, or a weight that isn't loaded.

---

## 13. Validation and edge cases

| Case                                                     | Behaviour                                                                 |
| -------------------------------------------------------- | ------------------------------------------------------------------------- |
| Free text not picked from suggestions                    | Geocoded on the server; top result; none → `LOCATION_NOT_FOUND`           |
| No road between the places, or a point far from roads    | `NO_ROUTE`, saying why                                                    |
| Point inside a truck-restricted city centre              | Valhalla retried with a 1 km snap; else OSRM with `NO_TRUCK_ROUTE`        |
| Trip starts outside the US and Europe                    | US rest rules with `RULES_ASSUMED`; no weight limit checked or claimed    |
| Location blocked or unavailable                          | The field explains it; typing and map picks still work                    |
| Naming a point fails                                     | Kept, labelled by its coordinates                                         |
| Origin ≈ destination (< 1 mi)                            | `SAME_LOCATION`                                                           |
| Departure > 15 min in the past, or > 7 days ahead        | `VALIDATION_ERROR` (7 days leaves room for the trip + 48 h in the forecast) |
| Arrival after the end of the forecast                    | `OUTSIDE_FORECAST_HORIZON`                                                |
| Load < 0 or > 80,000 lb (36,287 kg), or not a number      | `VALIDATION_ERROR`, in the unit it was typed in                           |
| Load + tare over the legal gross weight (US, EU)         | Allowed, with an `OVERWEIGHT` warning                                     |
| Interval not 10, 25 or 50                                | `VALIDATION_ERROR`                                                        |
| Route over 3,500 mi                                      | `TRIP_TOO_LONG`                                                           |
| Fewer than 3 distinct routes                             | What exists, with `FEWER_ROUTES`                                          |
| Valhalla down / span > 930 mi                            | OSRM, with `PROVIDER_FALLBACK` / `NO_TRUCK_PROFILE`                       |
| Too many forecast cells for the interval                 | `INTERVAL_TOO_FINE`, naming a wider spacing                               |
| A provider's free-tier limit                             | `503 UPSTREAM_RATE_LIMITED` with `Retry-After`, at once                   |
| Street search down                                       | Next provider; at worst cities only, and the input says so                |
| Any checkpoint missing weather                           | `502`; never ranked on partial data                                       |
| Heatmap fails                                            | Routes stay; retry on the map                                             |
| Every route has No Travel (or Severe) miles              | Red verdict, "Delay departure until conditions clear", and **Watch the next 48 hours** |
| No WebGL, or map code/tiles fail                         | Message with retry; the planner works in full                             |
| Value exactly on a threshold                             | Per §5.2; tested                                                          |
| Trip crosses time zones                                  | UTC inside; shown in the browser's zone with its abbreviation             |
| Changed request while one is in flight / double click    | Latest wins / joins the one in flight                                     |
| Phone: plan fails / back button on the map               | Stays on the form with the reason / returns to the form, values kept      |

---

## 14. Security

- **No accounts, no stored user data.** Inputs live only for the request and an anonymous cache.
- **Rate limits** (DRF throttles, per IP): plan 20/min, heatmap 30/min, geocode 60/min.
- **Strict, bounded validation** on every input (heatmap nodes ≤ 200, on the lattice, in bounds).
- **Same origin;** CORS only for the local Vite dev server.
- **Production Django:** `DEBUG=False`, security headers, HSTS behind the proxy, strict
  `ALLOWED_HOSTS`, secret key from the environment.
- **No SSRF:** provider URLs come only from settings, never from input.
- **Keys stay server-side** and out of logs (§7.5). `pip-audit` and `pnpm audit` run in CI.

---

## 15. Testing strategy

| Level            | Tool                                 | Covers                                                                                                    |
| ---------------- | ------------------------------------ | --------------------------------------------------------------------------------------------------------- |
| Domain unit      | pytest, parametrised tables          | Every threshold edge (24.9/25.0, 34.9/35.0…), load rules (30,000 vs 30,001), rounding, index vs level, each ranking criterion, tie-breaks, verdicts, HOS (0, 8 h, 8 h + 1 s, 11 h…), coverage adding to `D`, forecast interpolation |
| Service          | pytest + recorded provider responses | Orchestration, OSRM fallback, via-points, dedupe, caching, breakers, error mapping                        |
| API              | DRF `APIClient`                      | Validation, response schema, throttling                                                                   |
| Contract         | CI                                   | Generated TypeScript types match the backend schema                                                       |
| Frontend unit    | Vitest                               | Formatters, risk helpers, truck interpolation, heatmap kernel and expression                              |
| Frontend component | Vitest + Testing Library + axe     | Form validation, keyboard slider, card ↔ map selection, phone flow, accessibility                         |
| Manual           | Live app                             | Chicago → Denver (long, rest stops), Dallas → Houston (short, alternates), a trip in India (worldwide)     |

About 410 API tests (≥ 95% coverage of the domain) and 150 web tests.

---

## 16. Code quality and tooling

- **Python:** ruff (lint + format), mypy `--strict`, pytest + pytest-django; uv for dependencies.
- **TypeScript:** `strict` + `noUncheckedIndexedAccess`, oxlint (React, hooks, a11y, import,
  vitest rules), Prettier, Vitest; pnpm workspaces.
- **Pre-commit:** ruff, mypy, Prettier, oxlint, whitespace checks.
- **CI (GitHub Actions)** on every push: API (lint, types, tests, `pip-audit`), web (lint, types,
  tests, build), and the API-client drift check.
- **Conventions:** domain docstrings cite the rule they implement (§5, §6); thresholds live in one
  module that mirrors §5.

---

## 17. Repository structure

```
spotter-weather-routing/
├── apps/
│   ├── api/                    Django + DRF
│   │   ├── src/config/         settings (env-driven), urls, services.py (composition root)
│   │   ├── src/core/           http client, cache, errors, middleware, logging
│   │   ├── src/modules/
│   │   │   ├── shared/         geo.py: haversine, interpolation, simplification
│   │   │   ├── geocoding/      service, providers/ (geoapify, photon, open_meteo, nominatim)
│   │   │   ├── routing/        service, alternates, providers/ (valhalla, osrm)
│   │   │   ├── weather/        service, sampling, providers/open_meteo
│   │   │   ├── risk/           rules.py, recommend.py (pure)
│   │   │   └── trips/          views, serializers, service, eta, checkpoints, heatmap, regions
│   │   └── tests/              unit/, integration/, fixtures/
│   └── web/                    React + Vite + TS: src/features/*, src/lib, src/hooks, src/styles
├── packages/api-client/        TypeScript types generated from the OpenAPI schema
├── infra/                      docker/Dockerfile, docker-compose.yml
├── docs/                       DESIGN.md (this document), images/
├── .github/workflows/ci.yml
├── Makefile · render.yaml · .env.example · pyproject.toml · package.json
└── README.md · LICENSE
```

---

## 18. Deployment

```mermaid
---
config:
  look: handDrawn
  theme: neutral
---
flowchart TB
    dev(["git push main"]) --> gh["GitHub<br/>CI: lint, types, tests"]
    gh -->|"Render GitHub app<br/>(or Manual Deploy)"| build["Render builds the Dockerfile"]
    subgraph image["One container"]
        s1["Stage 1: Node 24<br/>builds the web app,<br/>pre-compressed"]
        s2["Stage 2: Python 3.12-slim<br/>Gunicorn 2 workers × 4 threads<br/>WhiteNoise serves the app<br/>non-root user"]
        s1 --> s2
    end
    build --> image
    image --> url(["spotter-weather-routing-p0hk<br/>.onrender.com"])
```

- **One container** (`infra/docker/Dockerfile`): Node builds the web app; Python serves Django
  through Gunicorn (120 s timeout) and the built app through WhiteNoise, from one origin.
  `make docker` runs the same image locally.
- **Render** (`render.yaml` blueprint): generates `DJANGO_SECRET_KEY`, trusts its own host name
  (`RENDER_EXTERNAL_HOSTNAME`), asks for the optional `GEOAPIFY_API_KEY`. Auto-deploy on push needs
  Render's GitHub app installed on the repository; otherwise use **Manual Deploy**.
- **Health check** `/api/v1/health/` is answered by the first middleware, before the host and
  HTTPS checks, because a platform probe may use the container's internal address over HTTP.
- **Free tier:** a tenth of a CPU and 512 MB; it sleeps after 15 minutes without traffic, and the
  first request then waits about 50 s. Any Docker host works with `DJANGO_SECRET_KEY` and
  `ALLOWED_HOSTS` set.

---

## 19. Future work

- **Shared cache:** Redis (`REDIS_URL`) so both workers and restarts share routes and forecasts.
- **Self-hosted Valhalla:** removes the 930 mi cap and the slowest step of a cold plan (§7.1).
- **Faster first result:** stream routes to the browser before the weather is scored.
- **AI trip briefing:** three plain sentences generated from the computed facts only, with the
  rule "AI narrates, rules decide": it could never change a level, the ranking or the verdict.
  Not built.

---

## 20. Build history

| Milestone        | Scope                                                                                        |
| ---------------- | -------------------------------------------------------------------------------------------- |
| M0 Foundation    | Monorepo, tooling, CI, health endpoint                                                       |
| M1 Domain        | Rules, ranking, HOS, checkpoints, geometry, heatmap grid, with full unit tests                |
| M2 Providers     | Geocoding, routing with alternates and fallback, batched weather, caching, budget, `/plan`, `/heatmap` |
| M3 Planner UI    | Form, autocomplete, cards, verdict, checkpoint table                                         |
| M4 Map           | Routes, risk segments, checkpoints, popups, stops, selection sync, five styles               |
| M5 Heatmap       | `/heatmap`, cross-faded layers, playback, truck marker                                       |
| M6 Hardening     | Edge cases, accessibility, loading and error states, budgets measured                         |
| M6b Worldwide    | Worldwide places, My location, map picks, draggable pins, US/EU rules, km/kg, phone layout    |
| M7 Ship          | Docker image, Render deploy, README, this document                                            |
| M8 Hardening (live) | Geoapify search, longer weather retries, plan CPU work halved for the free tier           |

---

## 21. Risks

| Risk                                                   | Likelihood | Impact | Mitigation                                                                  |
| ------------------------------------------------------ | ---------- | ------ | --------------------------------------------------------------------------- |
| Public Valhalla slow or down during review             | Medium     | High   | OSRM fallback, route cache, configurable URL (self-hostable)                |
| Open-Meteo per-minute limit during a demo              | Medium     | High   | Cells, batching, cache, per-plan budget, heatmap on demand, fast 503        |
| Photon unreachable                                     | High (seen) | Medium | Geoapify first, then Photon, then cities, with breakers; the UI says so      |
| Render cold start makes a bad first impression         | High       | Medium | Open the app before sharing or recording; noted in the README               |
| Odd alternates on short trips                          | Medium     | Medium | Overlap and 1.5× time filters, major-road snapping, honest warning          |
| Reviewer disagrees with an interpretation in §5        | Medium     | Medium | Each is written down with its reason (§22); thresholds in one module        |

---

## 22. Decision log

| ID   | Decision                                                                                   | Why                                                                                                                         |
| ---- | ------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------- |
| D-1  | Django + DRF, React + Vite                                                                 | Required by the brief; the map renders entirely in the browser, so no SSR framework                                         |
| D-2  | MapLibre GL + OpenFreeMap, Positron default, 5 styles                                      | Free, GPU-rendered, native heatmap, no key                                                                                  |
| D-3  | Valhalla truck routing, OSRM fallback                                                      | Weight-aware truck routes and alternates, no key                                                                            |
| D-4  | Open-Meteo, batched, 0.05° cells                                                           | No key, hourly, many locations per call                                                                                     |
| D-5  | Classify sustained wind; show gusts                                                        | The brief has one wind table; sustained wind is the standard measure. Gusts are shown for the driver's judgement            |
| D-6  | Add "fewest No Travel miles" as ranking rule 0                                             | Otherwise a route with No Travel stretches could beat one with only Severe                                                  |
| D-7  | Compare average risk at the displayed 0.01                                                 | An invisible difference must not outweigh travel time; the user can verify the ranking                                     |
| D-8  | Fail the plan if any checkpoint lacks weather                                              | Never call a route safe on partial data                                                                                     |
| D-9  | ETAs include Hours of Service breaks and rests                                             | Without them long-trip ETAs are hours off, and the wrong forecast is read                                                   |
| D-10 | Slider hour 0 = departure, with a moving truck                                             | Ties the heatmap to the driver's own timeline                                                                               |
| D-11 | Worldwide (was contiguous US)                                                              | The brief sets no area and every provider is worldwide; rest rules follow the origin's region, risk rules stay as written   |
| D-12 | No database, no Celery, no auth                                                            | Nothing to save or run in the background                                                                                    |
| D-13 | Stateless heatmap endpoint (client sends the nodes)                                        | No shared state across workers; nodes are validated and bounded                                                            |
| D-14 | Intervals include the lower bound; strict `>` only where the brief says                    | Resolves the overlapping edges of the brief's table                                                                         |
| D-15 | Classify after rounding to the displayed precision                                         | What the user sees always matches the label                                                                                 |
| D-16 | Load rules as written, though physics suggests the opposite                                | Fidelity to the brief; the discrepancy is documented                                                                        |
| D-17 | Trips over 930 mi (straight line) use OSRM, flagged `truck_aware: false`                   | The public Valhalla caps trips at 1,500 km; honest labelling beats a silent failure                                         |
| D-18 | Refuse plans over the weather budget (`INTERVAL_TOO_FINE`)                                 | The user chose the spacing; silently coarsening it would misstate the analysis                                              |
| D-19 | Geocoding: Geoapify (optional key), Photon, Open-Meteo, with circuit breakers              | Photon had long outages, each costing searches a timeout; Open-Meteo knows only cities, so streets vanished without a street search |
| D-20 | A 429 without a short `Retry-After` fails at once (`503 UPSTREAM_RATE_LIMITED`)            | Per-minute quotas don't reset in seconds; retrying spends more quota                                                        |
| D-21 | Animate the heatmap by cross-fading hour layers                                            | Opacity is a uniform applied in the same frame; a data-driven weight re-lays tiles out every frame                          |
| D-22 | Trip places live in a shared draft, edited by form and map                                 | Search, location, tap and drag must agree, so neither the form nor the map can own them                                     |
| D-23 | Imperial on the wire; metric is display only                                               | The brief's rules are in mph, in/hr and lb; converting at the edge keeps one source of truth                                |
| D-24 | Phones: a form screen, then a map screen with a pull-up sheet                              | A map squeezed above a form leaves both too small; one task per screen, and back works as expected                         |

---

## 23. Glossary

| Term           | Meaning                                                                          |
| -------------- | -------------------------------------------------------------------------------- |
| **Checkpoint** | A point every N miles where the weather is read at the truck's ETA               |
| **Coverage**   | The stretch of route a checkpoint stands for (half the distance to each neighbour) |
| **Corridor**   | The band within R miles of any route, where the heatmap is computed              |
| **ETA**        | Estimated time of arrival at a point, including rest stops                       |
| **HOS**        | Hours of Service: legal limits on a driver's driving time and rests              |
| **Tare**       | The weight of the empty truck and trailer                                        |
| **Verdict**    | Safety label of the recommended route: CLEAR, CAUTION, SEVERE or NO_SAFE_ROUTE   |
