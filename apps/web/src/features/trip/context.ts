import { createContext, useContext } from 'react'

import type { UserLocation } from '../../lib/geolocation'

export interface Point {
  lat: number
  lon: number
}

/** Free text, plus coordinates once the place is known (a suggestion, the map, the GPS). */
export interface PlaceValue {
  text: string
  point?: Point
}

export type PlaceField = 'origin' | 'destination'

/**
 * The trip being entered, shared by the form and the map (design doc §12.2): the map can set a
 * place (a tap, a dragged pin) and the form shows it, and the other way round.
 */
export interface TripDraft {
  origin: PlaceValue
  destination: PlaceValue
  setPlace: (field: PlaceField, next: PlaceValue | ((prev: PlaceValue) => PlaceValue)) => void
  swap: () => void
  /** The field the next tap on the map sets, if the user asked to pick one there. */
  picking: PlaceField | null
  setPicking: (field: PlaceField | null) => void
  userLocation: UserLocation | null
  setUserLocation: (location: UserLocation) => void
  /** Where to rank search results around: the user, or the part of the map in view. */
  searchNear: Point | null
  setViewCenter: (center: Point | null) => void
}

export const TripDraftContext = createContext<TripDraft | null>(null)

export function useTripDraft(): TripDraft {
  const draft = useContext(TripDraftContext)
  if (!draft) throw new Error('useTripDraft must be used inside <TripDraftProvider>')
  return draft
}

export function samePoint(a: Point | undefined, b: Point | undefined): boolean {
  return a !== undefined && b !== undefined && a.lat === b.lat && a.lon === b.lon
}
