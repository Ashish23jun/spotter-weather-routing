import type { PlanResponse, Route } from '@spotter/api-client'
import { useEffect, useId, useRef } from 'react'

import { formatDayTime, formatDuration } from '../../lib/format'
import { reveal } from '../../lib/reveal'
import { explainCheckpoint, riskInfo } from '../../lib/risk'
import { useUnits } from '../../lib/units'
import { RiskBar } from './RiskBar'

interface RouteCardsProps {
  plan: PlanResponse
  selectedId: string
  onSelect: (routeId: string) => void
}

/** Route options as a radio group: arrow keys move between routes, the selection is announced. */
export function RouteCards({ plan, selectedId, onSelect }: RouteCardsProps) {
  const name = useId()
  const routes = [...plan.routes].sort((a, b) => a.rank - b.rank)
  return (
    <fieldset className="route-cards">
      <legend className="section-title">
        {routes.length === 1 ? 'Route' : `${routes.length} routes, best first`}
      </legend>
      {routes.map((route) => (
        <RouteCard
          key={route.id}
          route={route}
          loadLb={plan.load_lb}
          name={name}
          selected={route.id === selectedId}
          onSelect={() => onSelect(route.id)}
        />
      ))}
    </fieldset>
  )
}

interface RouteCardProps {
  route: Route
  loadLb: number
  name: string
  selected: boolean
  onSelect: () => void
}

function RouteCard({ route, loadLb, name, selected, onSelect }: RouteCardProps) {
  const units = useUnits()
  const { metrics } = route
  const worst = route.checkpoints.find((c) => c.seq === metrics.worst_checkpoint_seq)
  const max = riskInfo(metrics.max_level)
  const restSeconds = route.total_seconds - route.drive_seconds

  // Selected later (on the map, say): bring the card into view. Not on first render, so a
  // new plan does not scroll the panel away from the form.
  const card = useRef<HTMLLabelElement>(null)
  const wasSelected = useRef(selected)
  useEffect(() => {
    if (selected && !wasSelected.current) reveal(card.current)
    wasSelected.current = selected
  }, [selected])

  return (
    <label ref={card} className={`route-card${selected ? ' is-selected' : ''}`}>
      <input
        type="radio"
        name={name}
        className="visually-hidden"
        checked={selected}
        onChange={onSelect}
        aria-label={`Route ${route.id}${route.recommended ? ', recommended' : ''}${route.via ? `, via ${route.via}` : ''}`}
      />
      <div className="route-card__head">
        <span className="route-letter" aria-hidden="true">
          {route.id}
        </span>
        <div className="route-card__title">
          <span className="route-card__via">
            {route.via ? `via ${route.via}` : `Route ${route.id}`}
          </span>
          <span className="route-card__badges">
            {route.recommended && <span className="badge badge--accent">Recommended</span>}
            <span className="badge">
              <span className="risk-dot" style={{ background: max.color }} />
              Worst: {max.label}
            </span>
          </span>
        </div>
      </div>

      <dl className="route-card__stats">
        <div>
          <dt>Distance</dt>
          <dd>{units.distance(route.distance_mi)}</dd>
        </div>
        <div>
          <dt>Driving</dt>
          <dd>{formatDuration(route.drive_seconds, { compact: true })}</dd>
        </div>
        <div>
          <dt>Total</dt>
          <dd
            title={
              restSeconds > 0
                ? `Includes ${formatDuration(restSeconds)} of breaks and rest`
                : undefined
            }
          >
            {formatDuration(route.total_seconds, { compact: true })}
          </dd>
        </div>
        <div>
          <dt>Arrive</dt>
          <dd>{formatDayTime(route.arrival)}</dd>
        </div>
      </dl>

      <RiskBar milesByLevel={metrics.miles_by_level} />

      <p className="route-card__foot">
        Average risk <strong>{metrics.avg_risk.toFixed(2)}</strong>
        {worst && worst.level > 0 && (
          <>
            {' · '}worst at {units.position(worst.mile)}: {explainCheckpoint(worst, loadLb, units)}
          </>
        )}
      </p>
    </label>
  )
}
