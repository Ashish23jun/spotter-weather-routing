# D-1: Django + DRF and React + Vite

**Status:** Accepted · **Design doc:** §8 Architecture, §11 Backend design, §12 Frontend design

## Context

The brief requires a Django backend and a React frontend. Within that, the backend could be plain
Django views, DRF or Django Ninja, and the frontend could be a Vite single-page app or a framework
with server rendering (Next.js). FastAPI was not an option.

## Decision

Use **Django REST Framework** with drf-spectacular for the API and its OpenAPI schema, and **React +
Vite + TypeScript** for a single-page app. Django serves the built app with WhiteNoise from the same
origin, so production needs no CORS and runs as one container.

## Consequences

- The OpenAPI schema generates the frontend's TypeScript types (`packages/api-client`), and CI fails
  when they go stale.
- The map renders entirely in the browser (MapLibre), so server rendering would add a second runtime
  and buy nothing.
- DRF's serializers validate every request, and its throttling gives per-IP rate limits with no
  extra service.
