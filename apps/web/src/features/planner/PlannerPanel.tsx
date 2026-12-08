import type { PlanRequest } from '@spotter/api-client'

import { useSelection } from '../selection/context'
import { PlanError, PlanResults, PlanSkeleton } from './PlanResults'
import { usePlan } from './queries'
import { selectedRoute } from './selection'
import { TripForm } from './TripForm'
import { type FieldErrors, isTripField } from './formModel'
import './planner.css'

interface PlannerPanelProps {
  request: PlanRequest | null
  onRequest: (request: PlanRequest) => void
  /** Shows the heatmap and plays the next 48 hours (offered when no route is safe). */
  onWatchWeather?: () => void
  /**
   * `full`: the form, then the results (desktop). `form`: the form and what stops a plan
   * (phones, where the results open on the map screen, design doc §12.2).
   */
  layout?: 'full' | 'form'
}

/** Left panel: the trip form, then the recommendation, route cards and checkpoint table. */
export function PlannerPanel({
  request,
  onRequest,
  onWatchWeather,
  layout = 'full',
}: PlannerPanelProps) {
  const plan = usePlan(request)
  const error = plan.error
  const fieldError = error && isTripField(error.field)
  const serverErrors: FieldErrors =
    fieldError && error.field ? { [error.field]: error.message } : {}

  return (
    <>
      <TripForm onSubmit={onRequest} busy={plan.isFetching} serverErrors={serverErrors} />
      <div className="planner-output" aria-live="polite" aria-busy={plan.isFetching}>
        {layout === 'full' ? (
          <PlanOutput request={request} onWatchWeather={onWatchWeather} />
        ) : (
          !plan.isFetching &&
          error &&
          !fieldError && <PlanError error={error} onRetry={() => void plan.refetch()} />
        )}
        {!request && <EmptyState />}
      </div>
    </>
  )
}

interface PlanOutputProps {
  request: PlanRequest | null
  onWatchWeather?: () => void
  /** Also show errors about a field (on the phone's map screen the form isn't in view). */
  fieldErrors?: boolean
  summaryAt?: 'start' | 'end'
}

/** The plan in progress, its error, or its results. */
export function PlanOutput({
  request,
  onWatchWeather,
  fieldErrors = false,
  summaryAt,
}: PlanOutputProps) {
  const plan = usePlan(request)
  const { selectedId, select } = useSelection()
  const error = plan.error
  const showError = error && (fieldErrors || !isTripField(error.field))
  if (plan.isFetching) return <PlanSkeleton />
  if (showError) return <PlanError error={error} onRetry={() => void plan.refetch()} />
  if (!plan.data) return null
  return (
    <PlanResults
      plan={plan.data}
      selectedId={selectedRoute(plan.data, selectedId)}
      onSelect={select}
      onWatchWeather={onWatchWeather}
      summaryAt={summaryAt}
    />
  )
}

function EmptyState() {
  return (
    <div className="empty-state">
      <p>
        Enter a trip to compare up to three truck routes. Each is checked against the hourly
        forecast at the time the truck will actually be there, then ranked by risk and time.
      </p>
      <ul>
        <li>Wind, rain and snow are classified per the safety rules.</li>
        <li>Heavy loads are more exposed to high wind.</li>
        <li>Rest breaks are included in arrival times.</li>
      </ul>
    </div>
  )
}
