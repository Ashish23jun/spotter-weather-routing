import type { PlanRequest } from '@spotter/api-client'

import { nextHalfHour, toLocalInputValue } from '../../lib/format'
import type { PlaceValue } from './PlaceInput'

export const INTERVALS = [10, 25, 50] as const
export type IntervalMi = (typeof INTERVALS)[number]

export const MAX_LOAD_LB = 80_000
const PAST_GRACE_MS = 15 * 60_000
const MAX_AHEAD_MS = 7 * 24 * 3600_000

export interface TripFormValues {
  origin: PlaceValue
  destination: PlaceValue
  /** `<input type="datetime-local">` value, in the browser's time zone. */
  departure: string
  /** Raw input text, so a half-typed number is never silently changed. */
  loadLb: string
  intervalMi: IntervalMi
  applyHos: boolean
}

/** Field names match the API's, so server errors land on the same fields. */
export type TripField = 'origin' | 'destination' | 'departure' | 'load_lb' | 'interval_mi'
export type FieldErrors = Partial<Record<TripField, string>>

export function initialValues(now: Date = new Date()): TripFormValues {
  return {
    origin: { text: '' },
    destination: { text: '' },
    departure: toLocalInputValue(nextHalfHour(now)),
    loadLb: '',
    intervalMi: 25,
    applyHos: true,
  }
}

function placeError(place: PlaceValue, what: string): string | undefined {
  if (place.point) return undefined
  return place.text.trim().length < 2 ? `Enter the ${what}.` : undefined
}

/** The same rules the API enforces (design doc §13), checked before sending. */
export function validate(values: TripFormValues, now: Date = new Date()): FieldErrors {
  const errors: FieldErrors = {}
  const origin = placeError(values.origin, 'origin')
  if (origin) errors.origin = origin
  const destination = placeError(values.destination, 'destination')
  if (destination) errors.destination = destination

  const departure = new Date(values.departure)
  if (!values.departure || Number.isNaN(departure.getTime())) {
    errors.departure = 'Enter a departure date and time.'
  } else if (departure.getTime() < now.getTime() - PAST_GRACE_MS) {
    errors.departure = "Departure can't be in the past."
  } else if (departure.getTime() > now.getTime() + MAX_AHEAD_MS) {
    errors.departure = 'Departure must be within the next 7 days.'
  }

  const load = values.loadLb.trim()
  const loadNumber = Number(load)
  if (load === '') errors.load_lb = 'Enter the load weight.'
  else if (!Number.isFinite(loadNumber)) errors.load_lb = 'Load must be a number of pounds.'
  else if (loadNumber < 0 || loadNumber > MAX_LOAD_LB)
    errors.load_lb = `Load must be between 0 and ${MAX_LOAD_LB.toLocaleString('en-US')} lb.`

  return errors
}

export function toPlanRequest(values: TripFormValues): PlanRequest {
  const place = (p: PlaceValue) => ({ text: p.text.trim(), ...(p.point ?? {}) })
  return {
    origin: place(values.origin),
    destination: place(values.destination),
    departure: new Date(values.departure).toISOString(),
    load_lb: Number(values.loadLb),
    interval_mi: values.intervalMi,
    apply_hos: values.applyHos,
  }
}

const FIELDS: readonly TripField[] = [
  'origin',
  'destination',
  'departure',
  'load_lb',
  'interval_mi',
]

export function isTripField(name: string | undefined): name is TripField {
  return FIELDS.includes(name as TripField)
}
