import type { Place } from '@spotter/api-client'
import { useQueryClient } from '@tanstack/react-query'
import { useCallback } from 'react'

import { apiRequest } from '../../lib/api'
import { type PlaceField, type PlaceValue, type Point, samePoint, useTripDraft } from './context'

/** "51.5074° N, 0.1278° W": what the server also calls a point it can't name. */
export function coordinatesLabel({ lat, lon }: Point): string {
  return `${Math.abs(lat).toFixed(4)}° ${lat >= 0 ? 'N' : 'S'}, ${Math.abs(lon).toFixed(4)}° ${lon >= 0 ? 'E' : 'W'}`
}

/**
 * Names a point (the user's location, a tap or a dragged pin). Cached per point; never fails:
 * without a name the coordinates are the label, and the trip can still be planned.
 */
export function useNamePoint() {
  const queryClient = useQueryClient()
  return useCallback(
    async (point: Point): Promise<string> => {
      const lat = Math.round(point.lat * 1e4) / 1e4
      const lon = Math.round(point.lon * 1e4) / 1e4
      try {
        const place = await queryClient.fetchQuery({
          queryKey: ['reverse-geocode', lat, lon],
          queryFn: ({ signal }) =>
            apiRequest<Place>(
              `/api/v1/reverse-geocode/?${new URLSearchParams({ lat: String(lat), lon: String(lon) })}`,
              { signal },
            ),
          staleTime: 60 * 60_000,
          retry: false,
        })
        return place.label
      } catch {
        return coordinatesLabel(point)
      }
    },
    [queryClient],
  )
}

/**
 * Sets a place from a point, at once (so the pin and form react immediately), then replaces the
 * placeholder with the point's name, unless the place has moved on meanwhile.
 */
export function useSetPlaceAt() {
  const { setPlace } = useTripDraft()
  const namePoint = useNamePoint()
  return useCallback(
    async (field: PlaceField, at: Point): Promise<PlaceValue> => {
      const point = { lat: at.lat, lon: at.lon } // only the position, whatever else `at` carries
      setPlace(field, { text: coordinatesLabel(point), point })
      const value = { text: await namePoint(point), point }
      setPlace(field, (prev) => (samePoint(prev.point, point) ? value : prev))
      return value
    },
    [setPlace, namePoint],
  )
}
