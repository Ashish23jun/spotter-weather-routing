# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Security

- Bumped djangorestframework 3.16.1 → 3.18.3 (PYSEC-2026-3827/3828, CVE-2026-114136/7/8).

### Added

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
