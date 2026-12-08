import type { Route } from '@spotter/api-client'

import { planFixture } from '../../test/fixtures'
import { checkpointKey, labelPositions, planBounds, planGeoJson } from './geojson'

function withGeometry(route: Route, geometry: number[][]): Route {
  return { ...route, geometry }
}

describe('planGeoJson', () => {
  const plan = planFixture()
  const geo = planGeoJson(plan)

  it('draws the best route last so it sits on top of the other grey lines', () => {
    expect(geo.routes.features.map((f) => f.properties.route)).toEqual(['B', 'C', 'A'])
  })

  it('keeps one feature per risk segment and per checkpoint, tagged with its route', () => {
    expect(geo.segments.features).toHaveLength(3)
    expect(geo.segments.features.every((f) => typeof f.properties.level === 'number')).toBe(true)
    expect(geo.checkpoints.features).toHaveLength(9)
    const windy = geo.checkpoints.features.find((f) => f.properties.key === 'B-1')
    expect(windy?.properties).toEqual({ key: 'B-1', route: 'B', seq: 1, level: 3 })
    expect(windy?.geometry.coordinates).toEqual([-100, 40])
  })

  it('gives every checkpoint a key unique across the plan', () => {
    const keys = geo.checkpoints.features.map((f) => f.properties.key)
    expect(new Set(keys).size).toBe(keys.length)
    expect(checkpointKey('C', 12)).toBe('C-12')
  })
})

describe('planBounds', () => {
  it('spans every route, south-west corner first', () => {
    const plan = planFixture()
    const [a, b, c] = plan.routes as [Route, Route, Route]
    plan.routes = [
      withGeometry(a, [
        [-97, 32],
        [-95, 30],
      ]),
      withGeometry(b, [
        [-98, 31],
        [-96, 29],
      ]),
      c,
    ]
    expect(planBounds(plan)).toEqual([
      [-100, 29],
      [-95, 40],
    ])
  })
})

describe('labelPositions', () => {
  // Two routes share their first and last stretch and split in the middle: A runs north,
  // B south. C is a third route with the same split as B, so B and C compete for space.
  const base = planFixture().routes
  const shared = [
    [-100, 40],
    [-99.5, 40],
  ]
  const end = [
    [-96.5, 40],
    [-96, 40],
  ]
  const north = [...shared, [-99, 41], [-98, 41.5], [-97, 41], ...end]
  const south = [...shared, [-99, 39], [-98, 38.5], [-97, 39], ...end]
  const southFar = [
    ...shared,
    [-99, 38.9],
    [-98, 38.4],
    [-97, 38.9],
    [-96.8, 38],
    [-96.6, 37],
    ...end,
  ]

  it('puts each label on the part of its route that no other route uses', () => {
    const [a, b] = base as [Route, Route]
    const labels = labelPositions([withGeometry(a, north), withGeometry(b, south)])
    expect(labels.A).toEqual([-98, 41.5])
    expect(labels.B).toEqual([-98, 38.5])
  })

  it('keeps labels of routes that run close together apart', () => {
    const [a, b, c] = base as [Route, Route, Route]
    const labels = labelPositions([
      withGeometry(a, north),
      withGeometry(b, southFar),
      withGeometry(c, south),
    ])
    const [bx = 0, by = 0] = labels.B ?? []
    const [cx = 0, cy = 0] = labels.C ?? []
    // Their middles are ~1.1° apart; B moves along its own stretch to keep 1.5° of room.
    expect(Math.hypot(bx - cx, by - cy)).toBeGreaterThanOrEqual(1.5)
  })

  it('falls back to the middle of the route when it shares all of it', () => {
    const [a, b] = base as [Route, Route]
    const labels = labelPositions([withGeometry(a, north), withGeometry(b, north)])
    expect(labels.A).toBeDefined()
    expect(labels.B).toBeDefined()
    expect(labels.A).not.toEqual(labels.B)
  })
})
