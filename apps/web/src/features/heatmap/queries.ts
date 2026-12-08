import type { HeatmapRequest, HeatmapResponse, PlanResponse } from '@spotter/api-client'
import { useQuery } from '@tanstack/react-query'

import { ApiError, apiRequest } from '../../lib/api'

/** The heatmap request for a plan, or null when the plan has no grid (HEATMAP_UNAVAILABLE). */
export function heatmapRequest(plan: PlanResponse | undefined): HeatmapRequest | null {
  const grid = plan?.heatmap_grid
  if (!plan || !grid) return null
  return {
    // The grid comes from the server's own list of lattice steps.
    step_deg: grid.step_deg as HeatmapRequest['step_deg'],
    nodes: grid.nodes,
    departure: plan.departure,
    load_lb: plan.load_lb,
  }
}

/**
 * Hourly risk for the plan's corridor, fetched only once the heatmap is switched on (each
 * node is one weather call against the free tier's per-minute limit, design doc §7.3) and
 * kept for the session: the slider never fetches.
 */
export function useHeatmap(plan: PlanResponse | undefined, enabled: boolean) {
  const request = heatmapRequest(plan)
  return useQuery<HeatmapResponse, ApiError>({
    queryKey: ['heatmap', request],
    queryFn: ({ signal }) =>
      apiRequest<HeatmapResponse>('/api/v1/heatmap/', { method: 'POST', body: request, signal }),
    enabled: enabled && request !== null,
    retry: false,
    staleTime: 30 * 60_000,
  })
}
