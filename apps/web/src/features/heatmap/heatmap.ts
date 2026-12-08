/**
 * The corridor heatmap (FR-8, design doc §12.3). One MapLibre heatmap layer per forecast hour,
 * each with a fixed weight, all added once. The slider only changes the opacity of the two
 * hours around the slider time (a cross-fade), which MapLibre applies without laying the tiles
 * out again: a data-driven weight would send every change through the worker, and layers at
 * opacity 0 skip their offscreen pass, so the other 47 cost nothing.
 */
import type { HeatmapResponse } from '@spotter/api-client'
import type { ExpressionSpecification } from 'maplibre-gl'
import type { FeatureCollection, Point } from 'geojson'

import { RISK_LEVELS } from '../../lib/risk'

/** Hours the API returns per node: departure hour + 0…48. */
export const HEATMAP_HOURS = 49

/** Opacity of the heatmap where it is fully shown. */
export const HEATMAP_ALPHA = 0.8

/** Kernel radius in lattice steps: σ = one step, so neighbours blend and the band has no stair-step edges. */
const RADIUS_PER_STEP = 3

/**
 * Sum of MapLibre's Gaussian kernel (σ = radius / 3, peak 0.3989) over a square lattice, per
 * unit weight, when the radius is `k` lattice steps: 0.3989 · 2π/9 · k². On a Mercator map the
 * north–south spacing is wider by 1/cos(lat), so the sum shrinks by cos(lat).
 */
const KERNEL_SUM = 0.3989422804014327 * ((2 * Math.PI) / 9) * RADIUS_PER_STEP ** 2

/** The heatmap fades out between these kernel radii (px): beyond that it is a blur, and slow. */
const FADE_START_PX = 300
const FADE_END_PX = 600

export type HourProps = Record<string, number>

export interface HeatmapField {
  collection: FeatureCollection<Point, HourProps>
  /** Number of hour layers with data. */
  hours: number
  /** Hours between the forecast's hour 0 and the departure (0 ≤ offset < 1). */
  offsetHours: number
  stepDeg: number
  /** Middle latitude of the corridor, for the Mercator correction. */
  midLat: number
}

export function hourProperty(hour: number): string {
  return `h${hour}`
}

/**
 * Risk index (0–4.99) → kernel weight. Shifted by half a level so calm weather still has
 * weight: a zero weight would look the same as "no data" outside the corridor.
 */
export function riskWeight(index: number): number {
  return (Math.min(4.99, Math.max(0, index)) + 0.5) / 5.5
}

/** Heatmap density (≈ weight inside the corridor) → risk index. */
function densityAt(index: number): number {
  return (index + 0.5) / 5.5
}

export function heatmapField(response: HeatmapResponse, departureIso: string): HeatmapField {
  const features = response.nodes.map((node, i) => {
    const values = response.values[i] ?? []
    const properties: HourProps = {}
    values.forEach((v, hour) => {
      properties[hourProperty(hour)] = Math.round(riskWeight(v) * 1000) / 1000
    })
    return {
      type: 'Feature' as const,
      geometry: { type: 'Point' as const, coordinates: [node[0] ?? 0, node[1] ?? 0] },
      properties,
    }
  })
  const lats = response.nodes.map((n) => n[1] ?? 0)
  const offset = (Date.parse(departureIso) / 1000 - response.start) / 3600
  return {
    collection: { type: 'FeatureCollection', features },
    hours: Math.min(HEATMAP_HOURS, response.hours),
    offsetHours: Math.min(Math.max(offset, 0), 0.999),
    stepDeg: response.step_deg,
    midLat: lats.length ? (Math.min(...lats) + Math.max(...lats)) / 2 : 0,
  }
}

/**
 * Opacity of every hour layer for a forecast hour `h` (fractional): layer ⌊h⌋ below, layer
 * ⌊h⌋+1 on top at α·f. The lower one gets α(1−f)/(1−αf) so that, composited, the two blend
 * linearly with a constant total opacity α (no dip half way between hours).
 */
export function hourOpacities(h: number, hours: number, alpha = HEATMAP_ALPHA): number[] {
  const opacities = Array.from({ length: HEATMAP_HOURS }, () => 0)
  if (hours <= 0 || alpha <= 0) return opacities
  const clamped = Math.min(Math.max(h, 0), hours - 1)
  const k = Math.floor(clamped)
  const f = clamped - k
  if (f === 0 || k + 1 >= hours) {
    opacities[k] = alpha
    return opacities
  }
  opacities[k] = (alpha * (1 - f)) / (1 - alpha * f)
  opacities[k + 1] = alpha * f
  return opacities
}

/** Pixels per degree of longitude at zoom 0 (MapLibre's world is 512 px wide at zoom 0). */
const PX_PER_DEG_Z0 = 512 / 360

function radiusAtZoom0(stepDeg: number): number {
  return RADIUS_PER_STEP * stepDeg * PX_PER_DEG_Z0
}

/** Zoom at which the kernel radius reaches `px`. */
function zoomForRadius(stepDeg: number, px: number): number {
  return Math.log2(px / radiusAtZoom0(stepDeg))
}

/** Kernel radius that keeps the lattice spacing filled at every zoom (doubles per zoom level). */
export function radiusExpression(stepDeg: number): ExpressionSpecification {
  const r0 = radiusAtZoom0(stepDeg)
  return ['interpolate', ['exponential', 2], ['zoom'], 0, r0, 24, r0 * 2 ** 24]
}

/** Scales density so that inside the corridor it equals the node weight. */
export function heatmapIntensity(midLat: number): number {
  const cos = Math.cos((Math.max(-80, Math.min(80, midLat)) * Math.PI) / 180)
  return 1 / (KERNEL_SUM * cos)
}

/** Layer opacity `a`, faded out as the kernel gets too large to be useful. */
export function opacityExpression(stepDeg: number, a: number): ExpressionSpecification | number {
  if (a === 0) return 0 // a constant 0 lets MapLibre skip the layer entirely
  return [
    'interpolate',
    ['linear'],
    ['zoom'],
    zoomForRadius(stepDeg, FADE_START_PX),
    a,
    zoomForRadius(stepDeg, FADE_END_PX),
    0,
  ]
}

function rgba(hex: string, alpha: number): string {
  const n = Number.parseInt(hex.slice(1), 16)
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`
}

/**
 * Density → colour. Each level's colour sits at the middle of its index band (level + 0.5),
 * so the heatmap agrees with the checkpoint colours (design doc §5.5). Low is lighter: the
 * corridor should read as "covered", not shout.
 */
export const HEATMAP_COLOR = [
  'interpolate',
  ['linear'],
  ['heatmap-density'],
  0,
  rgba(RISK_LEVELS[0]?.hex ?? '#16a34a', 0),
  ...RISK_LEVELS.flatMap((r) => [densityAt(r.level + 0.5), rgba(r.hex, r.level === 0 ? 0.5 : 0.9)]),
  1,
  rgba(RISK_LEVELS[4]?.hex ?? '#7e22ce', 0.95),
  // TypeScript can't type a spread `interpolate`; the test compiles it with MapLibre's spec.
] as unknown as ExpressionSpecification
