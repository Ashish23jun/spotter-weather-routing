import { formatDuration, formatMiles, nextHalfHour, toLocalInputValue } from './format'

describe('format', () => {
  it.each([
    [59, '1 min'],
    [3600, '1 h 00 min'],
    [13_680, '3 h 48 min'],
    [104_340, '28 h 59 min'],
  ])('formats %i s as %s', (seconds, text) => {
    expect(formatDuration(seconds)).toBe(text)
  })

  it('has a compact duration form', () => {
    expect(formatDuration(13_680, { compact: true })).toBe('3h 48m')
    expect(formatDuration(600, { compact: true })).toBe('10m')
  })

  it('formats miles with grouping', () => {
    expect(formatMiles(1_060.6)).toBe('1,061\u00a0mi')
    expect(formatMiles(12.34, 1)).toBe('12.3\u00a0mi')
  })

  it('rounds the default departure up to the next half hour', () => {
    expect(toLocalInputValue(nextHalfHour(new Date(2026, 11, 8, 14, 5)))).toBe('2026-12-08T14:30')
    expect(toLocalInputValue(nextHalfHour(new Date(2026, 11, 8, 14, 30)))).toBe('2026-12-08T15:00')
    expect(toLocalInputValue(nextHalfHour(new Date(2026, 11, 31, 23, 45)))).toBe('2027-01-01T00:00')
  })
})
