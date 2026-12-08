import type { Route } from '@spotter/api-client'

import { formatMiles } from '../../lib/format'
import { RISK_LEVELS } from '../../lib/risk'

/** Miles per risk level as one stacked bar (FR-7), with a text equivalent for screen readers. */
export function RiskBar({ milesByLevel }: { milesByLevel: Route['metrics']['miles_by_level'] }) {
  const total = RISK_LEVELS.reduce((sum, r) => sum + milesByLevel[r.key], 0)
  const parts = RISK_LEVELS.filter((r) => milesByLevel[r.key] > 0)
  const summary = parts.map((r) => `${r.label} ${formatMiles(milesByLevel[r.key])}`).join(', ')

  return (
    <div className="risk-bar">
      <span className="visually-hidden">Miles by risk: {summary}</span>
      <div className="risk-bar__track" aria-hidden="true">
        {parts.map((r) => (
          <span
            key={r.key}
            className="risk-bar__part"
            style={{ flexGrow: milesByLevel[r.key] / (total || 1), background: r.color }}
            title={`${r.label}: ${formatMiles(milesByLevel[r.key], 1)}`}
          />
        ))}
      </div>
      <ul className="risk-bar__legend" aria-hidden="true">
        {parts.map((r) => (
          <li key={r.key}>
            <span className="risk-dot" style={{ background: r.color }} />
            {r.label} {formatMiles(milesByLevel[r.key])}
          </li>
        ))}
      </ul>
    </div>
  )
}
