import type { PlanResponse } from '@spotter/api-client'

import { useEffect, useRef } from 'react'

import type { ApiError } from '../../lib/api'
import { reveal } from '../../lib/reveal'
import { useUnits } from '../../lib/units'
import { CheckpointTable } from './CheckpointTable'
import { Notices, RecommendationBanner } from './RecommendationBanner'
import { RouteCards } from './RouteCards'
import { tripDetails } from './tripDetails'

interface PlanResultsProps {
  plan: PlanResponse
  selectedId: string
  onSelect: (routeId: string) => void
  onWatchWeather?: () => void
  /** Where the trip summary goes: first, or after the routes (the phone sheet leads with the verdict). */
  summaryAt?: 'start' | 'end'
}

export function PlanResults({
  plan,
  selectedId,
  onSelect,
  onWatchWeather,
  summaryAt = 'start',
}: PlanResultsProps) {
  const units = useUnits()
  const selected = plan.routes.find((r) => r.id === selectedId) ?? plan.routes[0]
  const summary = (
    <p className="trip-summary">
      <strong>{plan.origin.label}</strong> → <strong>{plan.destination.label}</strong>
      <br />
      {tripDetails(plan, units)}
    </p>
  )
  return (
    <div className="results">
      {summaryAt === 'start' && summary}
      <RecommendationBanner recommendation={plan.recommendation} onWatchWeather={onWatchWeather} />
      <Notices notices={plan.warnings} rules={plan.driving_rules} />
      <RouteCards plan={plan} selectedId={selected?.id ?? ''} onSelect={onSelect} />
      {summaryAt === 'end' && summary}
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
  const banner = useRef<HTMLElement>(null)
  // On a phone the form fills the screen: bring the reason into view, not just announce it.
  useEffect(() => reveal(banner.current), [])
  return (
    <section
      ref={banner}
      className="banner banner--danger"
      role="alert"
      aria-labelledby="plan-error-title"
    >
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
