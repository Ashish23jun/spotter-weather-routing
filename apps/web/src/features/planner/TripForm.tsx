import type { PlanRequest } from '@spotter/api-client'
import { type FormEvent, useId, useState } from 'react'

import { timeZoneLabel } from '../../lib/format'
import { PlaceInput } from './PlaceInput'
import {
  type FieldErrors,
  INTERVALS,
  type TripField,
  type TripFormValues,
  initialValues,
  toPlanRequest,
  validate,
} from './formModel'

interface TripFormProps {
  onSubmit: (request: PlanRequest) => void
  busy: boolean
  /** Field errors from the last API answer (for example LOCATION_NOT_FOUND on destination). */
  serverErrors?: FieldErrors
}

export function TripForm({ onSubmit, busy, serverErrors = {} }: TripFormProps) {
  const id = useId()
  const [values, setValues] = useState<TripFormValues>(() => initialValues())
  const [errors, setErrors] = useState<FieldErrors>({})
  // A server error belongs to the input it was about; editing that field clears it.
  const [editedSinceSubmit, setEdited] = useState<ReadonlySet<TripField>>(new Set())

  function update<K extends keyof TripFormValues>(
    key: K,
    value: TripFormValues[K],
    field?: TripField,
  ) {
    setValues((v) => ({ ...v, [key]: value }))
    if (field) {
      setErrors(({ [field]: _cleared, ...rest }) => rest)
      setEdited((s) => new Set(s).add(field))
    }
  }

  function errorFor(field: TripField): string | undefined {
    return errors[field] ?? (editedSinceSubmit.has(field) ? undefined : serverErrors[field])
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    const found = validate(values)
    setErrors(found)
    setEdited(new Set())
    if (Object.keys(found).length > 0) {
      // Look after React has rendered the errors: before that, no field is marked invalid yet.
      const form = event.currentTarget
      requestAnimationFrame(() => form.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus())
      return
    }
    onSubmit(toPlanRequest(values))
  }

  const fieldId = (name: string) => `${id}-${name}`

  return (
    <form className="trip-form" onSubmit={submit} noValidate aria-label="Trip details">
      <div className="trip-form__places">
        <PlaceInput
          label="Origin"
          placeholder="City, address or place"
          value={values.origin}
          onChange={(v) => update('origin', v, 'origin')}
          error={errorFor('origin')}
        />
        <button
          type="button"
          className="trip-form__swap"
          aria-label="Swap origin and destination"
          title="Swap origin and destination"
          onClick={() => {
            setValues((v) => ({ ...v, origin: v.destination, destination: v.origin }))
            setErrors(({ origin: _o, destination: _d, ...rest }) => rest)
            setEdited((s) => new Set(s).add('origin').add('destination'))
          }}
        >
          ⇅
        </button>
        <PlaceInput
          label="Destination"
          placeholder="City, address or place"
          value={values.destination}
          onChange={(v) => update('destination', v, 'destination')}
          error={errorFor('destination')}
        />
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
            onChange={(e) => update('departure', e.target.value, 'departure')}
            aria-invalid={errorFor('departure') ? true : undefined}
            aria-describedby={fieldId('departure-msg')}
          />
          <FieldMessage id={fieldId('departure-msg')} error={errorFor('departure')} />
        </div>

        <div className={`field${errorFor('load_lb') ? ' has-error' : ''}`}>
          <label htmlFor={fieldId('load')}>
            Load <span className="field__unit">(lb)</span>
          </label>
          <input
            id={fieldId('load')}
            type="number"
            inputMode="numeric"
            min={0}
            max={80_000}
            step={500}
            placeholder="e.g. 38000"
            value={values.loadLb}
            onChange={(e) => update('loadLb', e.target.value, 'load_lb')}
            aria-invalid={errorFor('load_lb') ? true : undefined}
            aria-describedby={fieldId('load-msg')}
          />
          <FieldMessage
            id={fieldId('load-msg')}
            error={errorFor('load_lb')}
            hint="Cargo only; the truck's own weight is added."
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
                onChange={() => update('intervalMi', miles, 'interval_mi')}
              />
              {miles} mi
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
          Include federal rest breaks
          <span className="field__hint"> 11 h driving, 30 min break, 10 h off duty</span>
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
