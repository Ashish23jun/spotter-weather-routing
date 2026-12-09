import type { GeocodeResponse, PlanRequest, PlanResponse } from '@spotter/api-client'
import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { useDebouncedValue } from '../../hooks/useDebouncedValue'
import { ApiError, apiRequest } from '../../lib/api'
import type { Point } from '../trip/context'

export const GEOCODE_MIN_CHARS = 3
const GEOCODE_DEBOUNCE_MS = 300

/**
 * The plan for the last submitted request. A new request aborts the one in flight (the query
 * key changes and TanStack Query cancels through the AbortSignal), so the latest always wins.
 */
export function usePlan(request: PlanRequest | null) {
  return useQuery<PlanResponse, ApiError>({
    queryKey: ['plan', request],
    queryFn: ({ signal }) =>
      apiRequest<PlanResponse>('/api/v1/plan/', { method: 'POST', body: request, signal }),
    enabled: request !== null,
    // Never retry automatically: most errors are about the input, and a rate limit only
    // gets worse. The error panel offers a retry for transient failures.
    retry: false,
    staleTime: 5 * 60_000,
  })
}

/**
 * Place suggestions for an input, debounced and cached per query. `near` (whole degrees, see
 * the draft) ranks nearby places first without hiding well-known ones elsewhere. `limited`
 * means street search was down and only cities and towns were searched.
 */
export function useGeocode(text: string, near: Point | null = null) {
  const query = useDebouncedValue(text.trim(), GEOCODE_DEBOUNCE_MS)
  const enabled = query.length >= GEOCODE_MIN_CHARS
  const result = useQuery<GeocodeResponse, ApiError>({
    queryKey: ['geocode', query.toLowerCase(), near?.lat ?? null, near?.lon ?? null],
    queryFn: async ({ signal }) => {
      const params = new URLSearchParams({ q: query, limit: '5' })
      if (near) {
        params.set('lat', String(near.lat))
        params.set('lon', String(near.lon))
      }
      return apiRequest<GeocodeResponse>(`/api/v1/geocode/?${params}`, { signal })
    },
    enabled,
    retry: false,
    staleTime: 60 * 60_000,
    placeholderData: keepPreviousData,
  })
  return { ...result, enabled, settled: query === text.trim() }
}
