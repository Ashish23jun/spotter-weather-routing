/**
 * Plan → GeoJSON for the map. Built once per plan (design doc §12.3): selecting a route,
 * hovering or switching styles never rebuilds these, only layer filters change.
 */
import type { Checkpoint, PlanResponse, Route } from '@spotter/api-client'
import type { Feature, FeatureCollection, LineString, Point } from 'geojson'

export type LngLat = [number, number]
export type Bounds = [LngLat, LngLat]

export interface RouteProps {
  route: string
}

export interface SegmentProps {
  route: string
  level: number
}

export interface CheckpointProps {
  /** `${route}-${seq}`: unique across the plan, used for hover and focus filters. */
  key: string
  route: string
  seq: number
  level: number
}

export interface PlanGeoJson {
  routes: FeatureCollection<LineString, RouteProps>
  segments: FeatureCollection<LineString, SegmentProps>
  checkpoints: FeatureCollection<Point, CheckpointProps>
  bounds: Bounds
}

export function checkpointKey(routeId: string, seq: number): string {
  return `${routeId}-${seq}`
}

function asLngLat(coord: readonly number[]): LngLat {
  return [coord[0] ?? 0, coord[1] ?? 0]
}

function line<P>(coords: readonly (readonly number[])[], properties: P): Feature<LineString, P> {
  return {
    type: 'Feature',
    geometry: { type: 'LineString', coordinates: coords.map(asLngLat) },
    properties,
  }
}

function checkpointFeature(route: Route, c: Checkpoint): Feature<Point, CheckpointProps> {
  return {
    type: 'Feature',
    geometry: { type: 'Point', coordinates: [c.lon, c.lat] },
    properties: {
      key: checkpointKey(route.id, c.seq),
      route: route.id,
      seq: c.seq,
      level: c.level,
    },
  }
}

/** South-west and north-east corners around every route. */
export function planBounds(plan: PlanResponse): Bounds {
  let [west, south, east, north] = [Infinity, Infinity, -Infinity, -Infinity]
  for (const route of plan.routes) {
    for (const [lon = 0, lat = 0] of route.geometry) {
      west = Math.min(west, lon)
      east = Math.max(east, lon)
      south = Math.min(south, lat)
      north = Math.max(north, lat)
    }
  }
  return [
    [west, south],
    [east, north],
  ]
}

export function planGeoJson(plan: PlanResponse): PlanGeoJson {
  // Recommended route last so, among the grey inactive lines, it draws on top.
  const routes = [...plan.routes].sort((a, b) => b.rank - a.rank)
  return {
    routes: {
      type: 'FeatureCollection',
      features: routes.map((r) => line(r.geometry, { route: r.id })),
    },
    segments: {
      type: 'FeatureCollection',
      features: routes.flatMap((r) =>
        r.risk_segments.map((s) => line(s.coords, { route: r.id, level: s.level })),
      ),
    },
    checkpoints: {
      type: 'FeatureCollection',
      features: routes.flatMap((r) => r.checkpoints.map((c) => checkpointFeature(r, c))),
    },
    bounds: planBounds(plan),
  }
}

/**
 * Where to put each route's letter. Labels go on the part of a route that differs from the
 * others where possible (on a shared stretch they would sit on top of each other), and are
 * placed best route first, each as far as it can be from those already placed, preferring the
 * middle of its own stretch when there is room.
 */
export function labelPositions(routes: readonly Route[]): Record<string, LngLat> {
  const placed: LngLat[] = []
  const result: Record<string, LngLat> = {}
  for (const route of [...routes].sort((a, b) => a.rank - b.rank)) {
    const shared = new Set(
      routes.filter((o) => o.id !== route.id).flatMap((o) => o.geometry.map((c) => key(c))),
    )
    const own = route.geometry.filter((c) => !shared.has(key(c)))
    const pool = (own.length >= 3 ? own : route.geometry).map(asLngLat)
    const middle = (pool.length - 1) / 2
    let best: LngLat = pool[Math.floor(middle)] ?? [0, 0]
    let bestScore = -Infinity
    pool.forEach((point, i) => {
      // Room around the label counts up to LABEL_ROOM; beyond that, closeness to the middle.
      const room = Math.min(LABEL_ROOM, ...placed.map((p) => distance(p, point)))
      const score = room * pool.length - Math.abs(i - middle) / LABEL_ROOM
      if (score > bestScore) [best, bestScore] = [point, score]
    })
    placed.push(best)
    result[route.id] = best
  }
  return result
}

/** Degrees between label centres that count as "not overlapping" at a regional zoom. */
const LABEL_ROOM = 1.5

function distance(a: LngLat, b: LngLat): number {
  return Math.hypot(a[0] - b[0], a[1] - b[1])
}

function key(coord: readonly number[]): string {
  // ~1 km grid: routes that share a road match even if their vertices differ slightly.
  return `${(coord[0] ?? 0).toFixed(2)},${(coord[1] ?? 0).toFixed(2)}`
}
