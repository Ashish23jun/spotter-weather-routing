import type { Checkpoint, RiskLevel } from '@spotter/api-client'

import { type Units, unitsFor } from './units'

type MilesKey = 'low' | 'moderate' | 'high' | 'severe' | 'no_travel'

export interface RiskLevelInfo {
  level: RiskLevel
  label: string
  /** Key in `metrics.miles_by_level`. */
  key: MilesKey
  /** CSS custom property holding the level's colour (design doc §12.6). */
  color: string
  /** The same colour as hex, for MapLibre paint expressions (which can't read CSS). */
  hex: string
}

export const RISK_LEVELS: readonly RiskLevelInfo[] = [
  { level: 0, label: 'Low', key: 'low', color: 'var(--risk-low)', hex: '#16a34a' },
  { level: 1, label: 'Moderate', key: 'moderate', color: 'var(--risk-moderate)', hex: '#eab308' },
  { level: 2, label: 'High', key: 'high', color: 'var(--risk-high)', hex: '#f97316' },
  { level: 3, label: 'Severe', key: 'severe', color: 'var(--risk-severe)', hex: '#dc2626' },
  {
    level: 4,
    label: 'No Travel',
    key: 'no_travel',
    color: 'var(--risk-no-travel)',
    hex: '#7e22ce',
  },
]

export function riskInfo(level: number): RiskLevelInfo {
  const info = RISK_LEVELS[Math.min(4, Math.max(0, Math.trunc(level)))]
  if (!info) throw new Error(`unknown risk level ${level}`)
  return info
}

type Factor = Checkpoint['factors'][number]

const CONDITION_LABEL: Record<Factor['condition'], string> = {
  wind: 'Wind',
  rain: 'Rain',
  snow: 'Snow',
}

const UNITS: Record<Factor['condition'], string> = { wind: 'mph', rain: 'in/hr', snow: 'in/hr' }

/** The rule's own (imperial) value; in metric, the metric value first with it in brackets. */
function formatFactorValue(factor: Factor, units: Units): string {
  const digits = factor.condition === 'wind' ? 1 : 2
  const rule = `${factor.value.toFixed(digits)} ${UNITS[factor.condition]}`
  if (units.system === 'imperial') return rule
  const shown = factor.condition === 'wind' ? units.speed(factor.value) : units.rate(factor.value)
  return `${shown} (${rule})`
}

/**
 * Why a checkpoint has its level, in one line (FR-5), for example
 * "Wind 47.0 mph with a 35,000 lb load → No Travel (load rule)".
 */
export function explainCheckpoint(
  checkpoint: Checkpoint,
  loadLb: number,
  units: Units = unitsFor('imperial'),
): string {
  const factor =
    checkpoint.factors.find((f) => f.condition === checkpoint.dominant) ?? checkpoint.factors[0]
  const level = riskInfo(checkpoint.level).label
  if (!factor) return level
  const what = `${CONDITION_LABEL[factor.condition]} ${formatFactorValue(factor, units)}`
  if (factor.rule === 'THRESHOLD') return `${what} → ${level}`
  const pounds = `${loadLb.toLocaleString('en-US')} lb`
  const load = units.system === 'imperial' ? pounds : `${units.weight(loadLb)} (${pounds})`
  return `${what} with a ${load} load → ${level} (load rule)`
}
