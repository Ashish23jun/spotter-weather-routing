# Weather-Aware Truck Routing

A **React + Django** web app that helps a truck driver choose the safest route based on
**weather, load weight and travel time**.

> 🚧 Work in progress. The full README (screenshots, hosted URL, walkthrough video) arrives with
> milestone M7. Requirements, business rules and architecture are in
> **[docs/DESIGN.md](docs/DESIGN.md)**.

## Quick start

Requirements: [uv](https://docs.astral.sh/uv/), [pnpm](https://pnpm.io/) 10+, Node 22+.
No API keys are needed: every provider is free and keyless.

```bash
make setup   # install Python + JS dependencies
make dev     # API on http://127.0.0.1:8000, web on http://localhost:5173
```

## Common commands

| Command        | What it does                                               |
| -------------- | ---------------------------------------------------------- |
| `make check`   | Lint, type-check and test everything (what CI runs)        |
| `make test`    | Backend (pytest) and frontend (Vitest) tests               |
| `make client`  | Regenerate the TypeScript API types from the OpenAPI schema |
| `make build`   | Production build of the web app                            |
| `make help`    | List every target                                          |

## Repository layout

```
apps/api/              Django + DRF backend (src/config, src/core, src/modules/*)
apps/web/              React + Vite + TypeScript frontend (features/planner, features/map)
packages/api-client/   TypeScript types generated from the API's OpenAPI schema
docs/                  Design doc and decision records
```

## Tech stack

| Layer    | Choice                                                                 |
| -------- | ---------------------------------------------------------------------- |
| Backend  | Django 5.2, Django REST Framework, drf-spectacular, httpx               |
| Frontend | React 19, Vite, TypeScript (strict), TanStack Query                    |
| Map      | MapLibre GL JS via `react-map-gl`, OpenFreeMap vector styles           |
| Data     | Valhalla (truck routing), OSRM (fallback), Open-Meteo, Photon geocoder |
| Quality  | ruff, mypy (strict), pytest, oxlint, Prettier, Vitest, GitHub Actions  |

## License

[MIT](LICENSE)
