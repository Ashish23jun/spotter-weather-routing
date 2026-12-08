import type { PlanResponse } from '@spotter/api-client'

/** The user's pick if it is in this plan, otherwise the recommended route. */
export function selectedRoute(plan: PlanResponse, selectedId: string | null): string {
  return selectedId !== null && plan.routes.some((r) => r.id === selectedId)
    ? selectedId
    : plan.recommendation.route_id
}
