import type { PlanRequest } from '@spotter/api-client'
import { type FormEvent, useId, useState } from 'react'

import { timeZoneLabel } from '../../lib/format'
import { canLocate, currentLocation, LocationError } from '../../lib/geolocation'
import { useUnits } from '../../lib/units'
import { type PlaceField, useTripDraft } from '../trip/context'
import { useSetPlaceAt } from '../trip/naming'
import { PlaceInput } from './PlaceInput'
import {
  type FieldErrors,
  INTERVALS,
  MAX_LOAD,
  type TripField,
  type TripFormValues,
  initialValues,
  loadInPounds,
  toPlanRequest,
  validate,
} from './formModel'

interface TripFormProps {
  onSubmit: (request: PlanRequest) => void
  busy: boolean
  /** Field errors from the last API answer (for example LOCATION_NOT_FOUND on destination). */
  serverErrors?: FieldErrors
}

type LocalValues = Omit<TripFormValues, PlaceField>

const VALUE_OF: Record<TripField, keyof TripFormValues> = {
  origin: 'origin',
  destination: 'destination',
  departure: 'departure',
  load_lb: 'load',
  interval_mi: 'intervalMi',
}

export function TripForm({ onSubmit, busy, serverErrors = {} }: TripFormProps) {
  const id = useId()
  const draft = useTripDraft()
  const setPlaceAt = useSetPlaceAt()
  const units = useUnits()
  const [local, setLocal] = useState<LocalValues>(() => {
    const { origin: _o, destination: _d, ...rest } = initialValues()
    return rest
  })
  // An empty load field takes the display unit; a typed number keeps the unit it was typed in.
  const loadUnit = local.load.trim() === '' ? units.weightUnit : local.loadUnit
  const values: TripFormValues = {
    ...local,
    loadUnit,
    origin: draft.origin,
    destination: draft.destination,
  }
  const loadLb = loadInPounds(values)
  const otherUnitLoad =
    loadUnit !== units.weightUnit && values.load.trim() !== '' && Number.isFinite(loadLb)
      ? `About ${units.weight(loadLb)}. `
      : ''
  const [errors, setErrors] = useState<FieldErrors>({})
  // The values at the last submit. An error belongs to the value it was about: once that field
  // changes (typed here, or set on the map), its error goes.
  const [submitted, setSubmitted] = useState<TripFormValues | null>(null)
  const [locating, setLocating] = useState<PlaceField | null>(null)
  const [locateError, setLocateError] = useState<{ field: PlaceField; message: string } | null>(
    null,
  )

  function update<K extends keyof LocalValues>(key: K, value: LocalValues[K]) {
    setLocal((v) => ({ ...v, [key]: value }))
  }

  function errorFor(field: TripField): string | undefined {
    const key = VALUE_OF[field]
    if (submitted && submitted[key] !== values[key]) return undefined
    return errors[field] ?? serverErrors[field]
  }

  async function locateMe(field: PlaceField) {
    setLocateError(null)
    setLocating(field)
    try {
      const location = await currentLocation()
      draft.setUserLocation(location)
      await setPlaceAt(field, location)
    } catch (error) {
      const message =
        error instanceof LocationError ? error.message : "Couldn't find your location."
      setLocateError({ field, message })
    } finally {
      setLocating(null)
    }
  }

  function placeProps(field: PlaceField, label: string) {
    const picking = draft.picking === field
    return {
      label,
      placeholder: 'City, address or place',
      value: values[field],
      onChange: (v: typeof values.origin) => {
        draft.setPlace(field, v)
        if (locateError?.field === field) setLocateError(null)
      },
      error: errorFor(field),
      notice: locateError?.field === field ? locateError.message : undefined,
      busy: locating === field,
      near: draft.searchNear,
      actions: (
        <>
          {canLocate() && (
            <button
              type="button"
              className="link-button"
              onClick={() => void locateMe(field)}
              disabled={locating !== null}
              aria-label={`Use my location as the ${field}`}
            >
              <span aria-hidden="true">◎</span> My location
            </button>
          )}
          <button
            type="button"
            className={`link-button${picking ? ' is-active' : ''}`}
            onClick={() => draft.setPicking(picking ? null : field)}
            aria-pressed={picking}
            aria-label={`Pick the ${field} on the map`}
          >
            <span aria-hidden="true">⌖</span> On map
          </button>
        </>
      ),
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    const found = validate(values)
    setErrors(found)
    setSubmitted(values)
    if (Object.keys(found).length > 0) {
      // Look after React has rendered the errors: before that, no field is marked invalid yet.
      const form = event.currentTarget
      requestAnimationFrame(() => form.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus())
      return
    }
    draft.setPicking(null)
    onSubmit(toPlanRequest(values))
  }

  const fieldId = (name: string) => `${id}-${name}`

  return (
    <form className="trip-form" onSubmit={submit} noValidate aria-label="Trip details">
      <div className="trip-form__places">
        <PlaceInput {...placeProps('origin', 'Origin')} />
        <button
          type="button"
          className="trip-form__swap"
          aria-label="Swap origin and destination"
          title="Swap origin and destination"
          onClick={draft.swap}
        >
          ⇅
        </button>
        <PlaceInput {...placeProps('destination', 'Destination')} />
      </div>

      <div className="trip-form__row">
        <div className={`field${errorFor('departure') ? ' has-error' : ''}`}>
          <label htmlFor={fieldId('departure')}>
            Departure <span className="field__unit">({timeZoneLabel()})</span>
          </label>
          <input
            id={fieldId('departure')}
            type="datetime-local"
            value={values.departure}
            onChange={(e) => update('departure', e.target.value)}
            aria-invalid={errorFor('departure') ? true : undefined}
            aria-describedby={fieldId('departure-msg')}
          />
          <FieldMessage id={fieldId('departure-msg')} error={errorFor('departure')} />
        </div>

        <div className={`field${errorFor('load_lb') ? ' has-error' : ''}`}>
          <label htmlFor={fieldId('load')}>
            Load <span className="field__unit">({loadUnit})</span>
          </label>
          <input
            id={fieldId('load')}
            type="number"
            inputMode="numeric"
            min={0}
            max={MAX_LOAD[loadUnit]}
            step={loadUnit === 'kg' ? 250 : 500}
            placeholder={loadUnit === 'kg' ? 'e.g. 17000' : 'e.g. 38000'}
            value={values.load}
            onChange={(e) => setLocal((v) => ({ ...v, load: e.target.value, loadUnit }))}
            aria-invalid={errorFor('load_lb') ? true : undefined}
            aria-describedby={fieldId('load-msg')}
          />
          <FieldMessage
            id={fieldId('load-msg')}
            error={errorFor('load_lb')}
            hint={`${otherUnitLoad}Cargo only; the truck's own weight is added.`}
          />
        </div>
      </div>

      <fieldset className="field segmented" aria-describedby={fieldId('interval-msg')}>
        <legend>Weather checkpoint every</legend>
        <div className="segmented__options">
          {INTERVALS.map((miles) => (
            <label key={miles} className={values.intervalMi === miles ? 'is-active' : undefined}>
              <input
                type="radio"
                name={fieldId('interval')}
                className="visually-hidden"
                value={miles}
                checked={values.intervalMi === miles}
                onChange={() => update('intervalMi', miles)}
              />
              {units.distance(miles)}
            </label>
          ))}
        </div>
        <FieldMessage id={fieldId('interval-msg')} error={errorFor('interval_mi')} />
      </fieldset>

      <label className="checkbox">
        <input
          type="checkbox"
          checked={values.applyHos}
          onChange={(e) => update('applyHos', e.target.checked)}
        />
        <span>
          Include rest breaks
          <span className="field__hint">
            {' '}
            By the rules where the trip starts: US (11 h driving, 30 min break) or EU (9 h, 45 min
            break)
          </span>
        </span>
      </label>

      <button type="submit" className="button button--primary trip-form__submit" aria-busy={busy}>
        {busy ? 'Planning routes…' : 'Plan routes'}
      </button>
    </form>
  )
}

function FieldMessage({ id, error, hint }: { id: string; error?: string; hint?: string }) {
  if (error)
    return (
      <p id={id} className="field__error" role="alert">
        {error}
      </p>
    )
  return (
    <p id={id} className="field__hint">
      {hint ?? ' '}
    </p>
  )
}
