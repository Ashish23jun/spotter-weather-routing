import type { Place } from '@spotter/api-client'
import { type KeyboardEvent, useId, useState } from 'react'

import { GEOCODE_MIN_CHARS, useGeocode } from './queries'

/** Free text, plus coordinates once the user picks a suggestion. */
export interface PlaceValue {
  text: string
  point?: { lat: number; lon: number }
}

interface PlaceInputProps {
  label: string
  value: PlaceValue
  onChange: (value: PlaceValue) => void
  error?: string
  placeholder?: string
}

/**
 * Autocomplete following the WAI-ARIA combobox pattern: arrow keys move through suggestions,
 * Enter picks, Escape closes. Typing without picking is allowed; the server geocodes free text.
 */
export function PlaceInput({ label, value, onChange, error, placeholder }: PlaceInputProps) {
  const id = useId()
  const listId = `${id}-list`
  const hintId = `${id}-hint`
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)

  const picked = value.point !== undefined
  const geocode = useGeocode(picked ? '' : value.text)
  const suggestions: Place[] = geocode.enabled ? (geocode.data ?? []) : []
  const showList = open && !picked && suggestions.length > 0

  function pick(place: Place) {
    onChange({ text: place.label, point: { lat: place.lat, lon: place.lon } })
    setOpen(false)
    setActive(-1)
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      if (suggestions.length === 0) return
      event.preventDefault()
      setOpen(true)
      const step = event.key === 'ArrowDown' ? 1 : -1
      setActive((i) => (i + step + suggestions.length) % suggestions.length)
    } else if (event.key === 'Enter' && showList) {
      const place = suggestions[active]
      if (place) {
        event.preventDefault() // pick the suggestion instead of submitting the form
        pick(place)
      }
    } else if (event.key === 'Escape' && showList) {
      event.preventDefault()
      setOpen(false)
    }
  }

  let status = ''
  if (!picked && open && value.text.trim().length >= GEOCODE_MIN_CHARS) {
    if (geocode.isError) status = geocode.error.message
    else if (geocode.isFetching && suggestions.length === 0) status = 'Searching…'
    else if (geocode.settled && geocode.isSuccess && suggestions.length === 0)
      status = 'No matches in the contiguous US. You can still plan with this text.'
  }

  return (
    <div className={`field place-input${error ? ' has-error' : ''}`}>
      <label htmlFor={id}>{label}</label>
      <div className="place-input__control">
        <input
          id={id}
          type="text"
          role="combobox"
          autoComplete="off"
          spellCheck={false}
          placeholder={placeholder}
          aria-autocomplete="list"
          aria-expanded={showList}
          aria-controls={listId}
          aria-activedescendant={showList && active >= 0 ? `${listId}-${active}` : undefined}
          aria-invalid={error ? true : undefined}
          aria-describedby={hintId}
          value={value.text}
          onChange={(e) => {
            onChange({ text: e.target.value })
            setOpen(true)
            setActive(-1)
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => setOpen(false)}
          onKeyDown={onKeyDown}
        />
        {picked && (
          <span className="place-input__picked" title="Location picked from suggestions">
            <span className="visually-hidden">Picked</span>
          </span>
        )}
      </div>
      {/* WAI-ARIA combobox pattern; <datalist> can't be styled or announced consistently. */}
      {/* oxlint-disable-next-line jsx-a11y/prefer-tag-over-role */}
      <div id={listId} role="listbox" aria-label={`${label} suggestions`} hidden={!showList}>
        {suggestions.map((place, i) => (
          <div
            key={`${place.label}-${place.lat}-${place.lon}`}
            id={`${listId}-${i}`}
            // Focus stays in the input (aria-activedescendant); -1 keeps options out of tab order.
            tabIndex={-1}
            // oxlint-disable-next-line jsx-a11y/prefer-tag-over-role
            role="option"
            aria-selected={i === active}
            // mousedown, not click: keeps focus in the input so blur doesn't close the list first
            onMouseDown={(e) => {
              e.preventDefault()
              pick(place)
            }}
            onMouseEnter={() => setActive(i)}
          >
            {place.label}
          </div>
        ))}
      </div>
      <p
        id={hintId}
        className={error ? 'field__error' : 'field__hint'}
        role={error ? 'alert' : undefined}
      >
        {error ?? (status || ' ')}
      </p>
    </div>
  )
}
