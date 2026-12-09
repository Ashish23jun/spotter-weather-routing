import type { Notice } from '@spotter/api-client'

import { unitsFor } from '../../lib/units'
import { noticeText } from './notices'

const overweight: Notice = {
  code: 'OVERWEIGHT',
  message: 'Load plus truck (95,000 lb) exceeds the usual 40 t (88,185 lb) European limit.',
  gross_lb: 95_000,
  limit_lb: 88_185,
}

// Units keep the number and unit together with a no-break space; compare with plain spaces.
const text = (...args: Parameters<typeof noticeText>) =>
  noticeText(...args).replaceAll('\u00a0', ' ')

describe('noticeText', () => {
  it('shows an overweight truck in pounds or kilograms, with the region it was checked for', () => {
    expect(text(overweight, unitsFor('imperial'), 'EU')).toBe(
      'Load plus truck (95,000 lb) is over the usual European limit of 88,185 lb; ' +
        'an overweight permit is required.',
    )
    expect(text(overweight, unitsFor('metric'), 'EU')).toBe(
      'Load plus truck (43,091 kg) is over the usual European limit of 40,000 kg; ' +
        'an overweight permit is required.',
    )
    const us = { ...overweight, gross_lb: 85_000, limit_lb: 80_000 }
    expect(text(us, unitsFor('metric'), 'US')).toContain('over the US federal limit of 36,287 kg')
  })

  it("names no limit where the region's isn't known", () => {
    const heavy: Notice = {
      code: 'WEIGHT_LIMIT_UNKNOWN',
      message: 'Load plus truck is 85,000 lb.',
      gross_lb: 85_000,
      limit_lb: null,
    }
    const shown = text(heavy, unitsFor('metric'), 'US')
    expect(shown).toBe(
      "Load plus truck is 38,555 kg. We don't know the legal weight limit where this trip " +
        'starts; check whether it needs an overweight permit.',
    )
    expect(shown).not.toMatch(/US|lb/)
  })

  it('passes other notices through as the API wrote them', () => {
    const notice: Notice = {
      code: 'FEWER_ROUTES',
      message: 'Only one route was found.',
      gross_lb: null,
      limit_lb: null,
    }
    expect(text(notice, unitsFor('metric'), 'US')).toBe('Only one route was found.')
  })
})
