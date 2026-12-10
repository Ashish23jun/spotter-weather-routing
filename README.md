# Weather-Aware Truck Routing

A **React + Django** web app that helps a truck driver choose the safest route, weighing
**weather, load weight and travel time**. It finds three truck routes, reads the forecast at
the hour the truck will reach each point along them, and recommends one with a reason the
driver can check.

- **Live demo:** https://spotter-weather-routing-p0hk.onrender.com (free tier: the first visit
  after a quiet spell takes about 50 s to wake the server)
- **Walkthrough video:** https://www.loom.com/share/3e2f9584bdf0461a83c922300041d185
- **System design:** [docs/DESIGN.md](docs/DESIGN.md): architecture, rules, algorithms and
  decisions, with diagrams

![Chicago to Denver: three routes, the recommended one in risk colours, the truck at +14 h on its rest stop, and the weather heatmap around the corridor](docs/images/desktop.jpg)

## What it does

- **Three truck routes**, compared on distance, driving time and total time with rest stops.
  Routes come from Valhalla's truck profile, which knows the truck's weight; when the public
  server can't route a trip, OSRM takes over and the plan says the roads were not checked for
  trucks.
- **Weather at the truck's ETA, not now.** Checkpoints every 10, 25 or 50 miles each get the
  hourly forecast for the moment the truck gets there, including Hours of Service breaks and
  rests (US or EU rules, by where the trip starts).
- **A recommendation with its reason**, such as "0 Severe miles vs 42.5 on Route B", and a
  verdict: clear, caution, severe, or no safe route at this departure time.
- **A map you can scrub through time.** A slider from departure to arrival (at least 48 h) moves
  a truck along the selected route and plays a heatmap of risk around all routes. Scrubbing
  never touches the network.
- **Checkpoint detail:** wind, gusts, rain and snow at each ETA, the level each one scored and
  which one decided it.
- **Anywhere in the world**, in miles and pounds or kilometres and kilograms. Place search
  favours places near you, and you can use your location, tap the map or drag the pins.
- **Built for phones too:** a form screen, then a full-screen map with a pull-up sheet.

<img src="docs/images/phone.jpg" alt="The phone layout: map with routes, the timeline, and the recommendation in a pull-up sheet" width="300">

## How the recommendation works

The rules are the brief's, written out in full in [DESIGN.md §5](docs/DESIGN.md#5-business-rules-authoritative).

| Condition         | Low    | Moderate    | High        | Severe      | No Travel  |
| ----------------- | ------ | ----------- | ----------- | ----------- | ---------- |
| Wind (mph)        | < 25   | 25 – < 35   | 35 – < 45   | 45 – < 55   | ≥ 55       |
| Rain (in/hr)      | < 0.10 | 0.10 – < 0.25 | 0.25 – < 0.50 | 0.50 – 1.00 | > 1.00     |
| Snow (in/hr)      | < 0.5  | 0.5 – < 1.0 | 1.0 – < 2.0 | 2.0 – 3.0   | > 3.0      |

- **Load rules** raise the wind level: over 30,000 lb in 45–54 mph wind is No Travel; over
  40,000 lb in 35–44 mph wind is Severe.
- A checkpoint takes its **worst** condition. The brief's table overlaps at its edges (0.25 in/hr
  is in two columns), so every range includes its lower bound; values are rounded to what is
  displayed before they are classified, so a label always matches the number next to it.
- **Ranking:** fewest No Travel miles, then Severe miles, then High miles, then average risk
  (distance-weighted, compared at the 0.01 shown), then total time, then distance.

> **A domain note.** In real crosswinds, _empty or light_ trailers are the most likely to blow
> over; the brief raises the risk for _heavy_ loads instead. The app applies the brief as written
> ([D-16](docs/DESIGN.md#22-decision-log)).

## Run it

Requirements: [uv](https://docs.astral.sh/uv/), [pnpm](https://pnpm.io/) 10+ and Node 22+.
**No API keys needed:** every data provider is free and keyless. One optional free key,
`GEOAPIFY_API_KEY` ([geoapify.com](https://geoapify.com), 3,000 requests a day), makes street and
address search faster: Geoapify is asked first, and the keyless Photon only if it fails. Without
it, a Photon outage leaves cities and towns only, and the app says so. Put it in a `.env` file
(see `.env.example`).

```bash
make setup   # install Python and JS dependencies
make dev     # API on http://127.0.0.1:8000, web on http://localhost:5173
```

### The production image

The same single container that runs on Render: Node builds the web app, then Gunicorn runs
Django, which serves the built app with WhiteNoise from the same origin.

```bash
make docker  # build and run on http://localhost:8000
```

### Deploy to Render

The repository has a [`render.yaml`](render.yaml) blueprint. On [render.com](https://render.com),
choose **New → Blueprint** and pick this repository; Render generates the secret key, adds its
own host name and asks for the optional `GEOAPIFY_API_KEY`. To deploy on every push, install
[Render's GitHub app](https://github.com/apps/render) on the repository; otherwise use **Manual
Deploy**. Any Docker host works the same way: set `DJANGO_SECRET_KEY` and `ALLOWED_HOSTS` (see
[.env.example](.env.example)). The health check is `/api/v1/health/`.

## Commands

| Command        | What it does                                                 |
| -------------- | ------------------------------------------------------------ |
| `make check`   | Lint, type-check and test everything (what CI runs)          |
| `make test`    | Backend (pytest) and frontend (Vitest) tests                 |
| `make client`  | Regenerate the TypeScript API types from the OpenAPI schema  |
| `make build`   | Production build of the web app, pre-compressed              |
| `make docker`  | Build and run the production image                           |
| `make help`    | List every target                                            |

## How it's built

```
Browser ─ React + Vite + TS ─ MapLibre GL (WebGL) ─────────── OpenFreeMap tiles
   │ /api/* (same origin)
Django + DRF, one container
   views (thin) → trips.service ─┬─ geocoding ── Geoapify (optional), Photon, Open-Meteo, Nominatim
                                 ├─ routing ──── Valhalla (truck), OSRM (fallback)
                                 ├─ weather ──── Open-Meteo (batched, cached)
                                 └─ pure domain: risk rules, ranking, HOS, checkpoints, heatmap
```

- **The rules are pure functions** (`apps/api/src/modules/risk`, `trips/eta.py`,
  `trips/checkpoints.py`) with no I/O, tested boundary by boundary.
- **Providers sit behind interfaces** (`RoutingProvider`, `ForecastProvider`, `Geocoder`), with
  timeouts, retries, caching, a circuit breaker on the geocoder and a weather budget that keeps
  a plan inside Open-Meteo's free limits.
- **One contract:** drf-spectacular writes the OpenAPI schema, `openapi-typescript` turns it into
  the frontend's types, and CI fails when they drift.
- **The map stays smooth:** time lives in its own React context, so playback re-renders only the
  slider, the truck and the heatmap; the heatmap cross-fades one layer per hour instead of
  recomputing ([D-21](docs/DESIGN.md#22-decision-log)).
- **No database** ([D-12](docs/DESIGN.md#22-decision-log)): a plan is computed per request;
  the cache is in memory, or Redis with `REDIS_URL`.

```
apps/api/              Django + DRF (src/config, src/core, src/modules/*), pytest suite
apps/web/              React + Vite + TypeScript (src/features/*, src/lib)
packages/api-client/   TypeScript types generated from the API's OpenAPI schema
infra/docker/          Production Dockerfile; infra/docker-compose.yml runs it locally
docs/                  System design (DESIGN.md) and screenshots
```

## Quality

- **Backend:** ruff, mypy `--strict`, pytest with coverage (unit tests for every rule boundary,
  integration tests through the API with recorded provider responses).
- **Frontend:** TypeScript strict, oxlint (React hooks, accessibility), Prettier, Vitest with
  Testing Library and axe.
- **CI** (GitHub Actions) runs all of it, builds the web app, audits dependencies and checks the
  generated API types on every push.

## Assumptions and limits

- Truck tare weight is 35,000 lb (a tractor with a 53′ trailer); speed is capped at 65 mph.
- The driver starts fresh. Only the daily driving, break and rest limits are modeled; the
  weekly cycle can't bind on trips under 3,500 miles.
- Weight limits are checked in the US (80,000 lb) and Europe (40 t); elsewhere none is checked.
  Rest breaks outside the US and Europe follow US rules, and the plan says so.
- The public Valhalla server routes trips up to 930 miles in a straight line; longer trips use
  OSRM's car network, flagged on the plan. A self-hosted Valhalla removes the cap
  (`VALHALLA_URL`).
- No live traffic, road closures, bridge heights or hazmat rules.

## License

[MIT](LICENSE)
