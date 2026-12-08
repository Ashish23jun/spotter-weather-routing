import {
  createExpression,
  latest,
  type StylePropertySpecification,
} from '@maplibre/maplibre-gl-style-spec'
import type { HeatmapResponse } from '@spotter/api-client'

import { RISK_LEVELS } from '../../lib/risk'
import {
  HEATMAP_ALPHA,
  HEATMAP_COLOR,
  heatmapField,
  heatmapIntensity,
  hourOpacities,
  opacityExpression,
  radiusExpression,
  riskWeight,
} from './heatmap'

// `latest` is typed as plain JSON (strings widened); its entries are property specifications.
const paint = latest.paint_heatmap as unknown as Record<string, StylePropertySpecification>

function compile(property: string, expression: unknown) {
  const spec = paint[property]
  if (!spec) throw new Error(`no spec for ${property}`)
  const compiled = createExpression(expression, property, spec)
  if (compiled.result !== 'success')
    throw new Error(compiled.value.map((e) => e.message).join('; '))
  return compiled.value
}

const response: HeatmapResponse = {
  start: Date.parse('2026-12-09T03:00:00Z') / 1000,
  hours: 49,
  step_deg: 0.75,
  nodes: [
    [-90, 39],
    [-89.25, 42],
  ],
  values: [Array.from({ length: 49 }, (_, h) => h / 12), Array.from({ length: 49 }, () => 0)],
}

describe('heatmapField', () => {
  const field = heatmapField(response, '2026-12-09T03:30:00Z')

  it('gives every node one weight per hour', () => {
    const props = field.collection.features[0]?.properties ?? {}
    expect(Object.keys(props)).toHaveLength(49)
    expect(props.h0).toBeCloseTo(riskWeight(0), 3)
    expect(props.h48).toBeCloseTo(riskWeight(4), 3)
    expect(field.collection.features[1]?.geometry.coordinates).toEqual([-89.25, 42])
  })

  it('knows how far into the first forecast hour the departure is', () => {
    expect(field.offsetHours).toBeCloseTo(0.5)
    expect(field.hours).toBe(49)
    expect(field.midLat).toBe(40.5)
  })
})

describe('riskWeight', () => {
  it('keeps calm weather above zero and stays within 0–1', () => {
    expect(riskWeight(0)).toBeGreaterThan(0)
    expect(riskWeight(-1)).toBe(riskWeight(0))
    expect(riskWeight(9)).toBeLessThan(1)
    expect(riskWeight(2)).toBeGreaterThan(riskWeight(1.9))
  })
})

describe('hourOpacities', () => {
  it('shows exactly one hour on the hour', () => {
    const o = hourOpacities(5, 49)
    expect(o[5]).toBe(HEATMAP_ALPHA)
    expect(o.filter((a) => a > 0)).toHaveLength(1)
  })

  it.each([0.1, 0.25, 0.5, 0.9])('cross-fades linearly at constant total opacity (f = %f)', (f) => {
    const o = hourOpacities(7 + f, 49)
    const bottom = o[7] ?? 0
    const top = o[8] ?? 0
    expect(o.filter((a) => a > 0)).toHaveLength(2)
    // Source-over: top over bottom.
    expect(top + (1 - top) * bottom).toBeCloseTo(HEATMAP_ALPHA, 6)
    expect(top).toBeCloseTo(HEATMAP_ALPHA * f, 6) // the next hour's share
    expect((1 - top) * bottom).toBeCloseTo(HEATMAP_ALPHA * (1 - f), 6)
  })

  it('holds the last hour past the end and shows nothing when off', () => {
    expect(hourOpacities(60, 49)[48]).toBe(HEATMAP_ALPHA)
    expect(hourOpacities(-3, 49)[0]).toBe(HEATMAP_ALPHA)
    expect(hourOpacities(3, 49, 0).every((a) => a === 0)).toBe(true)
  })
})

describe('kernel calibration', () => {
  // MapLibre's heatmap kernel: weight · intensity · 0.3989 · exp(−4.5 (d/r)²).
  it.each([30, 40, 48])('makes density equal the weight inside the corridor at %i°N', (lat) => {
    const zoom = 5
    const step = 0.75
    const radius = compile('heatmap-radius', radiusExpression(step)).evaluate({ zoom }) as number
    const pxPerDeg = (512 * 2 ** zoom) / 360
    const dx = step * pxPerDeg
    const dy = dx / Math.cos((lat * Math.PI) / 180) // Mercator stretches latitude
    const weight = riskWeight(2.5)
    let density = 0
    for (let i = -20; i <= 20; i++)
      for (let j = -20; j <= 20; j++) {
        const d2 = ((i + 0.3) * dx) ** 2 + ((j + 0.6) * dy) ** 2 // a point between nodes
        density +=
          weight * heatmapIntensity(lat) * 0.3989422804014327 * Math.exp((-4.5 * d2) / radius ** 2)
      }
    expect(density / weight).toBeCloseTo(1, 1)
  })
})

describe('heatmap expressions', () => {
  it('are valid MapLibre heatmap paint values', () => {
    expect(() => compile('heatmap-color', HEATMAP_COLOR)).not.toThrow()
    expect(() => compile('heatmap-radius', radiusExpression(0.25))).not.toThrow()
    expect(() => compile('heatmap-opacity', opacityExpression(0.25, 0.5))).not.toThrow()
    expect(() => compile('heatmap-weight', ['get', 'h3'])).not.toThrow()
  })

  it('doubles the radius with each zoom level, so the lattice stays covered', () => {
    const radius = compile('heatmap-radius', radiusExpression(0.5))
    const at = (zoom: number) => radius.evaluate({ zoom }) as number
    expect(at(6) / at(5)).toBeCloseTo(2, 6)
  })

  it('fades out once the kernel is huge, and is a plain 0 when hidden', () => {
    const opacity = compile('heatmap-opacity', opacityExpression(0.75, 0.6))
    expect(opacity.evaluate({ zoom: 4 })).toBeCloseTo(0.6)
    expect(opacity.evaluate({ zoom: 12 })).toBe(0)
    expect(opacityExpression(0.75, 0)).toBe(0)
  })

  it('colours the middle of each level band with that level', () => {
    const color = compile('heatmap-color', HEATMAP_COLOR)
    for (const r of RISK_LEVELS) {
      const c = color.evaluate({ zoom: 5, heatmapDensity: riskWeight(r.level + 0.5) }) as {
        r: number
        g: number
        b: number
        a: number
      }
      const hex = Number.parseInt(r.hex.slice(1), 16)
      // Colours are premultiplied by alpha.
      expect(Math.round((c.r / c.a) * 255)).toBe((hex >> 16) & 255)
      expect(Math.round((c.g / c.a) * 255)).toBe((hex >> 8) & 255)
      expect(Math.round((c.b / c.a) * 255)).toBe(hex & 255)
    }
    const outside = color.evaluate({ zoom: 5, heatmapDensity: 0 }) as { a: number }
    expect(outside.a).toBe(0)
  })
})
