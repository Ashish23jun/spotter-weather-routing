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
}

/** Left panel: the trip form, then the recommendation, route cards and checkpoint table. */
export function PlannerPanel({ request, onRequest, onWatchWeather }: PlannerPanelProps) {
  const plan = usePlan(request)
  const { selectedId, select } = useSelection()
  const error = plan.error
  const fieldError = error && isTripField(error.field)
  const serverErrors: FieldErrors =
    fieldError && error.field ? { [error.field]: error.message } : {}

  return (
    <>
      <TripForm onSubmit={onRequest} busy={plan.isFetching} serverErrors={serverErrors} />
      <div className="planner-output" aria-live="polite" aria-busy={plan.isFetching}>
        {plan.isFetching && <PlanSkeleton />}
        {!plan.isFetching && error && !fieldError && (
          <PlanError error={error} onRetry={() => void plan.refetch()} />
        )}
        {!plan.isFetching && plan.data && (
          <PlanResults
            plan={plan.data}
            selectedId={selectedRoute(plan.data, selectedId)}
            onSelect={select}
            onWatchWeather={onWatchWeather}
          />
        )}
        {!request && <EmptyState />}
      </div>
    </>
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
