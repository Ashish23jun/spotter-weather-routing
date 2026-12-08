import { initialValues, toPlanRequest, validate, type TripFormValues } from './formModel'

const NOW = new Date(2026, 11, 8, 14, 5)

function values(overrides: Partial<TripFormValues> = {}): TripFormValues {
  return {
    ...initialValues(NOW),
    origin: { text: 'Dallas, TX' },
    destination: { text: 'Houston', point: { lat: 29.76, lon: -95.37 } },
    load: '38000',
    ...overrides,
  }
}

describe('trip form model', () => {
  it('defaults to the next half hour, 25 mi and rest breaks on', () => {
    expect(initialValues(NOW)).toMatchObject({
      departure: '2026-12-08T14:30',
      intervalMi: 25,
      applyHos: true,
    })
  })

  it('accepts a complete trip', () => {
    expect(validate(values(), NOW)).toEqual({})
  })

  it.each([
    [{ origin: { text: ' ' } }, 'origin', 'Enter the origin.'],
    [{ load: '' }, 'load_lb', 'Enter the load weight.'],
    [{ load: '80001' }, 'load_lb', 'Load must be between 0 and 80,000 lb.'],
    [{ load: '-5' }, 'load_lb', 'Load must be between 0 and 80,000 lb.'],
    [{ departure: '2026-12-08T13:30' }, 'departure', "Departure can't be in the past."],
    [{ departure: '2026-12-16T14:30' }, 'departure', 'Departure must be within the next 7 days.'],
    [{ departure: '' }, 'departure', 'Enter a departure date and time.'],
  ] as const)('rejects %o on %s', (overrides, field, message) => {
    expect(validate(values(overrides), NOW)).toEqual({ [field]: message })
  })

  it('takes the load in kilograms, checks it against the same limit and sends pounds', () => {
    expect(validate(values({ load: '36287', loadUnit: 'kg' }), NOW)).toEqual({})
    expect(validate(values({ load: '36288', loadUnit: 'kg' }), NOW)).toEqual({
      load_lb: 'Load must be between 0 and 36,287 kg.',
    })
    expect(validate(values({ load: 'x', loadUnit: 'kg' }), NOW)).toEqual({
      load_lb: 'Load must be a number of kilograms.',
    })
    expect(toPlanRequest(values({ load: '20000', loadUnit: 'kg' })).load_lb).toBeCloseTo(
      44_092.45,
      2,
    )
    expect(toPlanRequest(values({ load: '36287', loadUnit: 'kg' })).load_lb).toBeLessThanOrEqual(
      80_000,
    )
  })

  it('allows a departure up to 15 minutes in the past', () => {
    expect(validate(values({ departure: '2026-12-08T13:55' }), NOW)).toEqual({})
  })

  it('builds the API request, sending coordinates only for picked places', () => {
    const request = toPlanRequest(values({ departure: '2026-12-08T14:30', intervalMi: 10 }))
    expect(request).toEqual({
      origin: { text: 'Dallas, TX' },
      destination: { text: 'Houston', lat: 29.76, lon: -95.37 },
      departure: new Date(2026, 11, 8, 14, 30).toISOString(),
      load_lb: 38_000,
      interval_mi: 10,
      apply_hos: true,
    })
  })
})
