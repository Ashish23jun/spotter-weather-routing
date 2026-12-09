import type { Notice, PlanResponse } from '@spotter/api-client'

import type { Units } from '../../lib/units'

/** The limit each modeled region's OVERWEIGHT notice refers to (design doc §6.3). */
const LIMIT_NAME: Record<PlanResponse['driving_rules'], string> = {
  US: 'US federal limit',
  EU: 'usual European limit',
}

/**
 * A notice's text in the display units. The API writes weights in pounds; weight notices also
 * carry the numbers, so they are rebuilt here and read in kilograms in metric (design doc §10.2).
 */
export function noticeText(
  notice: Notice,
  units: Units,
  rules: PlanResponse['driving_rules'],
): string {
  const { code, gross_lb: gross, limit_lb: limit } = notice
  if (code === 'OVERWEIGHT' && gross != null && limit != null) {
    return (
      `Load plus truck (${units.weight(gross)}) is over the ${LIMIT_NAME[rules]} of ` +
      `${units.weight(limit)}; an overweight permit is required.`
    )
  }
  if (code === 'WEIGHT_LIMIT_UNKNOWN' && gross != null) {
    return (
      `Load plus truck is ${units.weight(gross)}. We don't know the legal weight limit where ` +
      `this trip starts; check whether it needs an overweight permit.`
    )
  }
  return notice.message
}
