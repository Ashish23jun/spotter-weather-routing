/**
 * Where the truck is at a time after departure (FR-8, design doc §12.3 technique 4).
 *
 * `vertex_offsets_s` is elapsed time, breaks included, so interpolating it directly would make
 * the truck creep through a 10-hour rest. Instead every vertex is mapped to driving time, the
 * slider time is mapped the same way, and the truck stands still while a stop is in progress.
 */
import type { Route, Stop } from '@spotter/api-client'

import { formatDayTime, formatDuration } from '../../lib/format'
import { type Units, unitsFor } from '../../lib/units'

export type LngLat = [number, number]

interface StopWindow {
  start: number
  end: number
  stop: Stop
}

export interface RouteClock {
  route: Route
  /** Driving seconds at each vertex (non-decreasing). */
  drive: number[]
  /** Miles at each vertex, scaled so the last equals `route.distance_mi`. */
  miles: number[]
  stops: StopWindow[]
}

export type TruckStatus =
  { kind: 'driving' } | { kind: 'stopped'; stop: Stop } | { kind: 'arrived' }

export interface TruckState {
  position: LngLat
  mile: number
  status: TruckStatus
}

const EARTH_RADIUS_MI = 3958.8

function haversineMi(a: readonly number[], b: readonly number[]): number {
  const rad = Math.PI / 180
  const [lon1 = 0, lat1 = 0] = a
  const [lon2 = 0, lat2 = 0] = b
  const dLat = (lat2 - lat1) * rad
  const dLon = (lon2 - lon1) * rad
  const h =
    Math.sin(dLat / 2) ** 2 + Math.cos(lat1 * rad) * Math.cos(lat2 * rad) * Math.sin(dLon / 2) ** 2
  return 2 * EARTH_RADIUS_MI * Math.asin(Math.min(1, Math.sqrt(h)))
}

/** Elapsed seconds → driving seconds: elapsed minus the stop time already spent. */
function driveAt(elapsed: number, stops: readonly StopWindow[]): number {
  let stopped = 0
  for (const s of stops) stopped += Math.min(Math.max(elapsed - s.start, 0), s.end - s.start)
  return elapsed - stopped
}

export function routeClock(route: Route, departureIso: string): RouteClock {
  const departure = Date.parse(departureIso)
  const stops = route.stops
    .map((stop) => ({
      start: (Date.parse(stop.start) - departure) / 1000,
      end: (Date.parse(stop.end) - departure) / 1000,
      stop,
    }))
    .sort((a, b) => a.start - b.start)
  const drive = route.vertex_offsets_s.map((t) => driveAt(t, stops))

  const raw = [0]
  for (let i = 1; i < route.geometry.length; i++)
    raw.push((raw[i - 1] ?? 0) + haversineMi(route.geometry[i - 1] ?? [], route.geometry[i] ?? []))
  const length = raw.at(-1) ?? 0
  const scale = length > 0 ? route.distance_mi / length : 0
  return { route, drive, miles: raw.map((m) => m * scale), stops }
}

/** Index of the last value ≤ `x` in a non-decreasing array (0 if none). */
function floorIndex(values: readonly number[], x: number): number {
  let lo = 0
  let hi = values.length - 1
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1
    if ((values[mid] ?? 0) <= x) lo = mid
    else hi = mid - 1
  }
  return lo
}

const lerp = (a: number, b: number, f: number) => a + (b - a) * f

export function truckAt(clock: RouteClock, elapsedSeconds: number): TruckState {
  const { route, drive, miles, stops } = clock
  const last = route.geometry.length - 1
  if (last < 0) return { position: [0, 0], mile: 0, status: { kind: 'arrived' } }

  const elapsed = Math.max(0, elapsedSeconds)
  if (elapsed >= route.total_seconds) {
    const [lon = 0, lat = 0] = route.geometry[last] ?? []
    return { position: [lon, lat], mile: route.distance_mi, status: { kind: 'arrived' } }
  }

  const d = driveAt(elapsed, stops)
  const i = Math.min(floorIndex(drive, d), last)
  const j = Math.min(i + 1, last)
  const span = (drive[j] ?? 0) - (drive[i] ?? 0)
  const f = span > 0 ? Math.min(1, (d - (drive[i] ?? 0)) / span) : 0
  const a = route.geometry[i] ?? []
  const b = route.geometry[j] ?? []
  const position: LngLat = [lerp(a[0] ?? 0, b[0] ?? 0, f), lerp(a[1] ?? 0, b[1] ?? 0, f)]
  const mile = lerp(miles[i] ?? 0, miles[j] ?? 0, f)

  const current = stops.find((s) => elapsed >= s.start && elapsed < s.end)
  return {
    position,
    mile,
    status: current ? { kind: 'stopped', stop: current.stop } : { kind: 'driving' },
  }
}

/** The truck's state in words, for the readout and the slider's spoken value. */
export function describeTruck(
  truck: TruckState,
  routeId: string,
  hours: number,
  units: Units = unitsFor('imperial'),
): string {
  const name = `Truck ${routeId}`
  if (hours <= 0) return `${name} at the start`
  switch (truck.status.kind) {
    case 'arrived':
      return `${name} has arrived`
    case 'stopped': {
      const { stop } = truck.status
      const length = formatDuration((Date.parse(stop.end) - Date.parse(stop.start)) / 1000)
      const kind = stop.type === 'break' ? 'break' : 'rest'
      return `${name} on ${length} ${kind} at ${units.distance(truck.mile)} until ${formatDayTime(stop.end)}`
    }
    default:
      return `${name} at ${units.distance(truck.mile)}`
  }
}
