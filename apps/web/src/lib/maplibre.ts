/**
 * MapLibre 6 loads its web worker from a separate module file. Let Vite emit it as a
 * hashed asset and point MapLibre at it; otherwise the worker URL 404s in production.
 */
import { setWorkerUrl } from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'

setWorkerUrl(workerUrl)
