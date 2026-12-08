import type { PlanResponse } from '@spotter/api-client'

import { formatDayTime, timeZoneLabel } from '../../lib/format'
import type { Units } from '../../lib/units'

const RULES: Record<PlanResponse['driving_rules'], string> = {
  US: 'US rest rules',
  EU: 'EU rest rules',
}

/** "Leaving Wed 12:30 AM with 42,000 lb · weather every 25 mi · US rest rules · times in CST" */
export function tripDetails(plan: PlanResponse, units: Units): string {
  return [
    `Leaving ${formatDayTime(plan.departure)} with ${units.weight(plan.load_lb)}`,
    `weather every ${units.distance(plan.interval_mi)}`,
    plan.apply_hos ? RULES[plan.driving_rules] : 'no rest breaks',
    `times in ${timeZoneLabel(new Date(plan.departure))}`,
  ].join(' · ')
}
