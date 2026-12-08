import type { PlanResponse } from '@spotter/api-client'

import type { ApiError } from '../../lib/api'
import { formatDayTime, timeZoneLabel } from '../../lib/format'
import { CheckpointTable } from './CheckpointTable'
import { Notices, RecommendationBanner } from './RecommendationBanner'
import { RouteCards } from './RouteCards'

interface PlanResultsProps {
  plan: PlanResponse
  selectedId: string
  onSelect: (routeId: string) => void
  onWatchWeather?: () => void
}

export function PlanResults({ plan, selectedId, onSelect, onWatchWeather }: PlanResultsProps) {
  const selected = plan.routes.find((r) => r.id === selectedId) ?? plan.routes[0]
  return (
    <div className="results">
      <p className="trip-summary">
        <strong>{plan.origin.label}</strong> → <strong>{plan.destination.label}</strong>
        <br />
        Leaving {formatDayTime(plan.departure)} with {plan.load_lb.toLocaleString('en-US')} lb ·
        weather every {plan.interval_mi} mi · times in {timeZoneLabel(new Date(plan.departure))}
      </p>
      <RecommendationBanner recommendation={plan.recommendation} onWatchWeather={onWatchWeather} />
      <Notices notices={plan.warnings} />
      <RouteCards plan={plan} selectedId={selected?.id ?? ''} onSelect={onSelect} />
      {selected && <CheckpointTable route={selected} loadLb={plan.load_lb} />}
    </div>
  )
}

const ERROR_TITLES: Record<string, string> = {
  NO_ROUTE: 'No drivable route',
  TRIP_TOO_LONG: 'Trip too long',
  OUTSIDE_FORECAST_HORIZON: 'Beyond the weather forecast',
  UPSTREAM_RATE_LIMITED: 'Weather service busy',
  UPSTREAM_UNAVAILABLE: 'A data service is unavailable',
  UPSTREAM_TIMEOUT: 'A data service timed out',
  RATE_LIMITED: 'Too many requests',
  NETWORK_ERROR: 'Connection problem',
}

/** Errors that don't belong to a form field. Field errors are shown on the field instead. */
export function PlanError({ error, onRetry }: { error: ApiError; onRetry: () => void }) {
  return (
    <section className="banner banner--danger" role="alert" aria-labelledby="plan-error-title">
      <h2 id="plan-error-title" className="banner__title">
        {ERROR_TITLES[error.code] ?? "Couldn't plan this trip"}
      </h2>
      <p className="banner__reason">{error.message}</p>
      {(error.isTransient || error.status === 429) && (
        <button type="button" className="button" onClick={onRetry}>
          Try again
        </button>
      )}
    </section>
  )
}

export function PlanSkeleton() {
  return (
    <div className="results results--loading" aria-hidden="true">
      <div className="skeleton skeleton--banner" />
      {[0, 1, 2].map((i) => (
        <div key={i} className="skeleton skeleton--card" />
      ))}
    </div>
  )
}
