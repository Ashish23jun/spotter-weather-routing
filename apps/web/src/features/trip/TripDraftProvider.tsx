import { type ReactNode, useCallback, useMemo, useState } from 'react'

import type { UserLocation } from '../../lib/geolocation'
import {
  type PlaceField,
  type PlaceValue,
  type Point,
  type TripDraft,
  TripDraftContext,
} from './context'

const EMPTY: PlaceValue = { text: '' }

/** Rounds the map centre so panning a little doesn't change the search bias (or its cache key). */
function coarse(center: Point | null): Point | null {
  return center && { lat: Math.round(center.lat), lon: Math.round(center.lon) }
}

export function TripDraftProvider({ children }: { children: ReactNode }) {
  const [places, setPlaces] = useState<Record<PlaceField, PlaceValue>>({
    origin: EMPTY,
    destination: EMPTY,
  })
  const [picking, setPicking] = useState<PlaceField | null>(null)
  const [userLocation, setUserLocation] = useState<UserLocation | null>(null)
  const [viewCenter, setViewCenterState] = useState<Point | null>(null)

  // Stable setters: effects and callbacks can depend on them without re-running.
  const setPlace = useCallback<TripDraft['setPlace']>(
    (field, next) =>
      setPlaces((p) => ({ ...p, [field]: typeof next === 'function' ? next(p[field]) : next })),
    [],
  )
  const swap = useCallback(
    () => setPlaces((p) => ({ origin: p.destination, destination: p.origin })),
    [],
  )
  const setViewCenter = useCallback(
    (center: Point | null) =>
      setViewCenterState((prev) => {
        const next = coarse(center)
        return prev?.lat === next?.lat && prev?.lon === next?.lon ? prev : next
      }),
    [],
  )

  const value = useMemo<TripDraft>(
    () => ({
      origin: places.origin,
      destination: places.destination,
      setPlace,
      swap,
      picking,
      setPicking,
      userLocation,
      setUserLocation,
      searchNear: userLocation
        ? { lat: Math.round(userLocation.lat), lon: Math.round(userLocation.lon) }
        : viewCenter,
      setViewCenter,
    }),
    [places, picking, userLocation, viewCenter, setPlace, swap, setViewCenter],
  )
  return <TripDraftContext.Provider value={value}>{children}</TripDraftContext.Provider>
}
