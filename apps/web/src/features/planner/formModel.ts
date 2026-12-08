import type { PlanRequest } from '@spotter/api-client'

import { nextHalfHour, toLocalInputValue } from '../../lib/format'
import { KG_PER_LB } from '../../lib/units'
import type { PlaceValue } from '../trip/context'

export const INTERVALS = [10, 25, 50] as const
export type IntervalMi = (typeof INTERVALS)[number]

export const MAX_LOAD_LB = 80_000
export type LoadUnit = 'lb' | 'kg'
/** The largest load the API accepts, in each unit (kg rounded down, so it stays allowed). */
export const MAX_LOAD: Record<LoadUnit, number> = {
  lb: MAX_LOAD_LB,
  kg: Math.floor(MAX_LOAD_LB * KG_PER_LB),
}
const PAST_GRACE_MS = 15 * 60_000
const MAX_AHEAD_MS = 7 * 24 * 3600_000

export interface TripFormValues {
  origin: PlaceValue
  destination: PlaceValue
  /** `<input type="datetime-local">` value, in the browser's time zone. */
  departure: string
  /** Raw input text, so a half-typed number is never silently changed. */
  load: string
  /** The unit `load` was typed in. Kept with the number, so switching units never changes it. */
  loadUnit: LoadUnit
  intervalMi: IntervalMi
  applyHos: boolean
}

/** Field names match the API's, so server errors land on the same fields. */
export type TripField = 'origin' | 'destination' | 'departure' | 'load_lb' | 'interval_mi'
export type FieldErrors = Partial<Record<TripField, string>>

export function initialValues(now: Date = new Date(), loadUnit: LoadUnit = 'lb'): TripFormValues {
  return {
    origin: { text: '' },
    destination: { text: '' },
    departure: toLocalInputValue(nextHalfHour(now)),
    load: '',
    loadUnit,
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

  const load = values.load.trim()
  const loadNumber = Number(load)
  const max = MAX_LOAD[values.loadUnit]
  if (load === '') errors.load_lb = 'Enter the load weight.'
  else if (!Number.isFinite(loadNumber))
    errors.load_lb = `Load must be a number of ${values.loadUnit === 'kg' ? 'kilograms' : 'pounds'}.`
  else if (loadNumber < 0 || loadNumber > max)
    errors.load_lb = `Load must be between 0 and ${max.toLocaleString('en-US')} ${values.loadUnit}.`

  return errors
}

/** The load in pounds, the API's unit. */
export function loadInPounds(values: Pick<TripFormValues, 'load' | 'loadUnit'>): number {
  const n = Number(values.load)
  return values.loadUnit === 'kg' ? Math.min(n / KG_PER_LB, MAX_LOAD_LB) : n
}

export function toPlanRequest(values: TripFormValues): PlanRequest {
  const place = (p: PlaceValue) => ({ text: p.text.trim(), ...(p.point ?? {}) })
  return {
    origin: place(values.origin),
    destination: place(values.destination),
    departure: new Date(values.departure).toISOString(),
    load_lb: loadInPounds(values),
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
