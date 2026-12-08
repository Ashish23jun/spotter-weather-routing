import type { Checkpoint, Route } from '@spotter/api-client'
import { type CSSProperties, useEffect, useRef } from 'react'

import { formatDayTime, formatDuration, timeZoneLabel } from '../../lib/format'
import { explainCheckpoint, riskInfo } from '../../lib/risk'
import { reveal } from '../../lib/reveal'
import { useSelection } from '../selection/context'
import { timelineRows } from './timeline'

function weatherDetail(c: Checkpoint): string {
  const w = c.weather
  const parts = [`Wind ${w.wind_mph.toFixed(0)}, gusts ${w.gust_mph.toFixed(0)} mph`]
  if (w.rain_in_hr > 0) parts.push(`rain ${w.rain_in_hr.toFixed(2)} in/hr`)
  if (w.snow_in_hr > 0) parts.push(`snow ${w.snow_in_hr.toFixed(2)} in/hr`)
  return parts.join(' · ')
}

interface CheckpointTableProps {
  route: Route
  loadLb: number
}

/**
 * Weather and risk at each checkpoint, at the truck's ETA (FR-3 to FR-5). Rows use
 * `content-visibility: auto`, so the browser skips laying out rows that are off screen.
 */
export function CheckpointTable({ route, loadLb }: CheckpointTableProps) {
  const rows = timelineRows(route)
  const worstSeq = route.metrics.worst_checkpoint_seq
  const zone = timeZoneLabel(new Date(route.checkpoints[0]?.eta ?? route.arrival))
  const { focus, setFocus } = useSelection()
  const focusedSeq = focus?.route === route.id ? focus.seq : null

  return (
    <table className="checkpoints">
      <caption className="section-title">
        Route {route.id}: {route.checkpoints.length} checkpoints
        {route.stops.length > 0 &&
          `, ${route.stops.length} rest stop${route.stops.length > 1 ? 's' : ''}`}
      </caption>
      <thead>
        <tr>
          <th scope="col">Mile</th>
          <th scope="col">ETA ({zone})</th>
          <th scope="col">Weather at ETA</th>
          <th scope="col">Risk</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) =>
          row.kind === 'stop' ? (
            <tr key={`stop-${row.stop.start}`} className="checkpoints__stop">
              <td>{Math.round(row.mile)}</td>
              <td>{formatDayTime(row.stop.start)}</td>
              <td colSpan={2}>
                {row.stop.type === 'break' ? 'Break' : 'Rest'},{' '}
                {formatDuration((Date.parse(row.stop.end) - Date.parse(row.stop.start)) / 1000)},
                until {formatDayTime(row.stop.end)}
              </td>
            </tr>
          ) : (
            <CheckpointRow
              key={`cp-${row.checkpoint.seq}`}
              checkpoint={row.checkpoint}
              loadLb={loadLb}
              worst={row.checkpoint.seq === worstSeq && row.checkpoint.level > 0}
              last={row.checkpoint.seq === route.checkpoints.length - 1}
              focused={row.checkpoint.seq === focusedSeq}
              onShow={() => setFocus({ route: route.id, seq: row.checkpoint.seq })}
            />
          ),
        )}
      </tbody>
    </table>
  )
}

interface CheckpointRowProps {
  checkpoint: Checkpoint
  loadLb: number
  worst: boolean
  last: boolean
  focused: boolean
  onShow: () => void
}

function CheckpointRow({
  checkpoint: c,
  loadLb,
  worst,
  last,
  focused,
  onShow,
}: CheckpointRowProps) {
  const risk = riskInfo(c.level)
  const row = useRef<HTMLTableRowElement>(null)
  useEffect(() => {
    // Picked on the map: bring the row into view without jumping if it already is.
    if (focused) reveal(row.current)
  }, [focused])
  const classes = [worst && 'is-worst', focused && 'is-focused'].filter(Boolean).join(' ')
  const mile = c.mile.toFixed(c.mile % 1 === 0 ? 0 : 1)
  return (
    <tr ref={row} className={classes || undefined} aria-current={focused ? 'true' : undefined}>
      <td>
        <button
          type="button"
          className="checkpoints__show"
          onClick={onShow}
          aria-label={`Show mile ${mile} on the map`}
        >
          {mile}
        </button>
        {c.seq === 0 && <span className="checkpoints__tag">Start</span>}
        {last && <span className="checkpoints__tag">End</span>}
      </td>
      <td>{formatDayTime(c.eta)}</td>
      <td>
        <span className="checkpoints__summary">
          {c.weather.summary}, {Math.round(c.weather.temp_f)}°F
        </span>
        <span className="checkpoints__detail">{weatherDetail(c)}</span>
      </td>
      <td>
        <span className="risk-chip" style={{ '--chip': risk.color } as CSSProperties}>
          {risk.label}
        </span>
        {c.level > 0 && <span className="checkpoints__detail">{explainCheckpoint(c, loadLb)}</span>}
        {worst && <span className="visually-hidden"> (worst on this route)</span>}
      </td>
    </tr>
  )
}
