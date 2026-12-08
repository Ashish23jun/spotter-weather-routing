import type { Route } from '@spotter/api-client'

import { planFixture } from '../../test/fixtures'
import { describeTruck, routeClock, truckAt } from './truck'

const DEPARTURE = '2026-12-09T00:00:00Z'
const H = 3600

/**
 * Due east along the 40th parallel: 4 h of driving to the first vertex, a 30 min break,
 * then 2 h to the end. Elapsed offsets include the break.
 */
function route(): Route {
  const base = planFixture().routes[0] as Route
  return {
    ...base,
    distance_mi: 300,
    total_seconds: 6.5 * H,
    geometry: [
      [-100, 40],
      [-98, 40],
      [-97, 40],
    ],
    vertex_offsets_s: [0, 4 * H, 6.5 * H],
    stops: [
      {
        type: 'break',
        mile: 200,
        lat: 40,
        lon: -98,
        start: '2026-12-09T04:00:00Z',
        end: '2026-12-09T04:30:00Z',
      },
    ],
  }
}

describe('truckAt', () => {
  const clock = routeClock(route(), DEPARTURE)

  it('starts at the origin', () => {
    expect(truckAt(clock, 0)).toMatchObject({
      position: [-100, 40],
      mile: 0,
      status: { kind: 'driving' },
    })
  })

  it('moves along the route in driving time', () => {
    const truck = truckAt(clock, 2 * H)
    expect(truck.position[0]).toBeCloseTo(-99)
    expect(truck.mile).toBeCloseTo(100, 0)
  })

  it('stands still during a stop instead of creeping through it', () => {
    const early = truckAt(clock, 4 * H + 60)
    const late = truckAt(clock, 4.5 * H - 60)
    expect(early.status).toMatchObject({ kind: 'stopped', stop: { type: 'break' } })
    expect(early.position).toEqual(late.position)
    expect(early.position[0]).toBeCloseTo(-98)
  })

  it('carries on after the stop', () => {
    const truck = truckAt(clock, 5.5 * H) // 1 h of the last 2 h leg
    expect(truck.status.kind).toBe('driving')
    expect(truck.position[0]).toBeCloseTo(-97.5)
  })

  it('waits at the destination once it has arrived', () => {
    expect(truckAt(clock, 30 * H)).toMatchObject({
      position: [-97, 40],
      mile: 300,
      status: { kind: 'arrived' },
    })
  })

  it('scales miles to the route distance', () => {
    expect(clock.miles.at(-1)).toBeCloseTo(300)
  })
})

describe('describeTruck', () => {
  const clock = routeClock(route(), DEPARTURE)

  it('says where the truck is in words', () => {
    expect(describeTruck(truckAt(clock, 0), 'A', 0)).toBe('Truck A at the start')
    expect(describeTruck(truckAt(clock, 2 * H), 'A', 2)).toBe('Truck A at 100 mi')
    expect(describeTruck(truckAt(clock, 4.2 * H), 'A', 4.2)).toMatch(
      /^Truck A on 30 min break at 200 mi until /,
    )
    expect(describeTruck(truckAt(clock, 40 * H), 'A', 40)).toBe('Truck A has arrived')
  })
})
