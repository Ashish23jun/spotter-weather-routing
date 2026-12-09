import type { PlanResponse, Route } from '@spotter/api-client'
import { type CSSProperties, useId, useMemo } from 'react'

import { formatDayTime, formatDuration } from '../../lib/format'
import { useUnits } from '../../lib/units'
import { HEATMAP_SPAN_HOURS, PAGE_HOURS, STEP_HOURS, timelineTicks, usePlayback } from './context'
import './playback.css'
import { describeTruck, routeClock, truckAt } from './truck'

export type HeatmapStatus = 'unavailable' | 'off' | 'loading' | 'ready' | 'error'

interface TimelineBarProps {
  plan: PlanResponse
  route: Route
  heatmap: {
    status: HeatmapStatus
    /** Why it failed, when status is 'error'. */
    error?: string
    onToggle: () => void
    onRetry: () => void
  }
}

/** A tick this close to the arrival mark (share of the bar) gives way to its label. */
const TICK_CLEARANCE = 0.08

/**
 * The timeline under the map (FR-8): play/pause, slider, readout, heatmap switch. It runs from
 * departure for the heatmap's 48 hours, or to the selected truck's arrival when that is later.
 * The bar shows the trip: teal up to an arrival mark, then striped where only the forecast goes
 * on. Play stops at the arrival; playing again goes on through the forecast.
 */
export function TimelineBar({ plan, route, heatmap }: TimelineBarProps) {
  const { hours, end, arrive, playing, seek, play, pause } = usePlayback()
  const sliderId = useId()
  const clock = useMemo(() => routeClock(route, plan.departure), [route, plan.departure])
  const at = new Date(Date.parse(plan.departure) + hours * 3_600_000).toISOString()
  const when = formatDayTime(at)
  const after = hours > 0 ? `+${formatDuration(hours * 3600, { compact: true })}` : 'Departure'
  const units = useUnits()
  const truck = describeTruck(truckAt(clock, hours * 3600), route.id, hours, units)
  const heatmapOn = heatmap.status === 'loading' || heatmap.status === 'ready'
  const pastHeatmap = heatmapOn && hours > HEATMAP_SPAN_HOURS
  const arriveShare = arrive / end
  // Long trips end at their arrival: the end of the bar says it, so no mark.
  const marksArrival = end - arrive >= 1
  // Past the arrival with forecast left to play: play goes on from here, not from the start.
  const playsForecast = marksArrival && hours >= arrive && hours < end
  const rail = {
    '--arrive': `${arriveShare * 100}%`,
    '--progress': `${(hours / end) * 100}%`,
  } as CSSProperties
  const detail = `${after} · ${truck}${pastHeatmap ? ` · Heatmap ends at +${HEATMAP_SPAN_HOURS}h` : ''}`

  return (
    <section className="timeline" aria-label="Forecast timeline">
      <button
        type="button"
        className="timeline__play"
        onClick={playing ? pause : () => play()}
        aria-label={
          playing ? 'Pause' : playsForecast ? 'Play the forecast after arrival' : 'Play the trip'
        }
      >
        {playing ? <PauseIcon /> : <PlayIcon />}
      </button>

      <div className="timeline__track" style={rail}>
        <label htmlFor={sliderId} className="visually-hidden">
          Time after departure
        </label>
        <div className="timeline__slider">
          <div className="timeline__rail" aria-hidden="true">
            <span className="timeline__rail-trip" />
            {marksArrival && <span className="timeline__rail-weather" />}
            <span className="timeline__rail-done" />
            {marksArrival && <span className="timeline__rail-arrive" />}
          </div>
          <input
            id={sliderId}
            type="range"
            min={0}
            max={end}
            step={STEP_HOURS}
            value={hours}
            onChange={(e) => seek(Number(e.target.value))}
            onKeyDown={(e) => {
              // Arrows move 15 minutes (native); PageUp/PageDown jump 3 hours.
              const jump = e.key === 'PageUp' ? PAGE_HOURS : e.key === 'PageDown' ? -PAGE_HOURS : 0
              if (jump) {
                e.preventDefault()
                seek(hours + jump)
              }
            }}
            aria-valuetext={`${when}, ${hours > 0 ? `${formatDuration(hours * 3600)} after departure` : 'departure'}. ${truck}`}
          />
        </div>
        <div className="timeline__ticks" aria-hidden="true">
          {timelineTicks(end)
            .filter(
              (t) => t === 0 || !marksArrival || Math.abs(t / end - arriveShare) >= TICK_CLEARANCE,
            )
            .map((t) => {
              // Shifted by its own share of the width, so the first and last stay inside the track.
              const share = `${(t / end) * 100}%`
              return (
                <span key={t} style={{ left: share, transform: `translateX(-${share})` }}>
                  {t === 0 ? '0' : `+${t}h`}
                </span>
              )
            })}
          {marksArrival && (
            // Centred on the mark, or kept inside the bar near either end.
            <span
              className="timeline__tick-arrive"
              style={{
                transform: `translateX(-${arriveShare < 0.1 ? 0 : arriveShare > 0.9 ? 100 : 50}%)`,
              }}
            >
              Arrive
            </span>
          )}
        </div>
      </div>

      <p className="timeline__readout">
        <strong>{when}</strong>
        {/* Shortened with an ellipsis when narrow; the title has it all. */}
        <span title={detail}>{detail}</span>
      </p>

      <HeatmapSwitch {...heatmap} />
    </section>
  )
}

function HeatmapSwitch({ status, error, onToggle, onRetry }: TimelineBarProps['heatmap']) {
  if (status === 'error')
    return (
      <div className="timeline__heatmap is-error" role="alert">
        <span>{error ?? 'The heatmap could not load.'}</span>
        <button type="button" onClick={onRetry}>
          Retry
        </button>
        <button type="button" onClick={onToggle}>
          Hide
        </button>
      </div>
    )
  const on = status === 'loading' || status === 'ready'
  return (
    <button
      type="button"
      className={`timeline__heatmap${on ? ' is-on' : ''}`}
      aria-pressed={on}
      aria-busy={status === 'loading'}
      disabled={status === 'unavailable'}
      title={
        status === 'unavailable'
          ? 'This trip is too long for the corridor heatmap'
          : 'Risk around all routes at the slider time'
      }
      onClick={onToggle}
    >
      <span className="timeline__heatmap-swatch" aria-hidden="true" />
      {/* Only one of the two shows, by screen width (playback.css). */}
      <span className="timeline__heatmap-long">
        {status === 'loading' ? 'Loading heatmap…' : 'Weather heatmap'}
      </span>
      <span className="timeline__heatmap-short">
        {status === 'loading' ? 'Loading…' : 'Heatmap'}
      </span>
    </button>
  )
}

function PlayIcon() {
  return (
    <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" focusable="false">
      <path fill="currentColor" d="M8 5.5v13l10.5-6.5z" />
    </svg>
  )
}

function PauseIcon() {
  return (
    <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" focusable="false">
      <path fill="currentColor" d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z" />
    </svg>
  )
}
