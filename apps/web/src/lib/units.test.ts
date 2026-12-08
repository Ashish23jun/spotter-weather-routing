import { act, renderHook } from '@testing-library/react'

import { checkpoint } from '../test/fixtures'
import { explainCheckpoint } from './risk'
import { defaultUnits, setUnitSystem, unitsFor, useUnits } from './units'

describe('units', () => {
  it('formats imperial values as the API sends them, never wrapping the unit away', () => {
    const u = unitsFor('imperial')
    expect(u.distance(1_060.6)).toBe('1,061 mi')
    expect(u.distance(12.34, 1)).toBe('12.3 mi')
    expect(u.weight(42_000)).toBe('42,000 lb')
    expect(u.speed(38)).toBe('38 mph')
    expect(u.rate(0.25)).toBe('0.25 in/hr')
    expect(u.temperature(31.6)).toBe('32°F')
    expect(u.position(123.4)).toBe('mile 123')
  })

  it('converts to metric for display', () => {
    const u = unitsFor('metric')
    expect(u.distance(100)).toBe('161 km')
    expect(u.distanceValue(10)).toBeCloseTo(16.09, 2)
    expect(u.weight(42_000)).toBe('19,051 kg')
    expect(u.speed(38)).toBe('61 km/h')
    expect(u.rate(0.25)).toBe('6.4 mm/hr')
    expect(u.temperature(32)).toBe('0°C')
    expect(u.position(100)).toBe('km 161')
  })

  it.each([
    ['en-US', 'imperial'],
    ['en-LR', 'imperial'],
    ['en-GB', 'metric'],
    ['de-DE', 'metric'],
    ['hi-IN', 'metric'],
    ['en', 'imperial'], // likely region US
    ['not a locale', 'metric'],
  ] as const)('defaults %s to %s', (language, system) => {
    expect(defaultUnits(language)).toBe(system)
  })

  it('switches everywhere at once and remembers the choice', () => {
    const { result } = renderHook(() => useUnits())
    expect(result.current.system).toBe('imperial')
    act(() => setUnitSystem('metric'))
    expect(result.current.distance(1)).toBe('2 km')
    expect(localStorage.getItem('units')).toBe('metric')
  })

  it('explains a rule in metric with the rule’s own value in brackets', () => {
    const c = checkpoint({
      level: 3,
      dominant: 'wind',
      factors: [{ condition: 'wind', value: 38, level: 3, rule: 'LOAD_WIND_35_44_OVER_40000_LB' }],
    })
    expect(explainCheckpoint(c, 42_000, unitsFor('metric'))).toMatch(
      /^Wind 61 km\/h \(38\.0 mph\) with a 19,051 kg \(42,000 lb\) load → Severe/,
    )
  })
})
