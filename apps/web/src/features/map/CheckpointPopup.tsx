import type { Checkpoint } from '@spotter/api-client'
import type { CSSProperties } from 'react'
import { Popup } from 'react-map-gl/maplibre'

import { formatDayTime } from '../../lib/format'
import { explainCheckpoint, riskInfo } from '../../lib/risk'
import { useUnits } from '../../lib/units'

interface CheckpointPopupProps {
  routeId: string
  checkpoint: Checkpoint
  loadLb: number
  onClose: () => void
}

/** Full details for a clicked checkpoint (FR-4, FR-5). */
export function CheckpointPopup({ routeId, checkpoint: c, loadLb, onClose }: CheckpointPopupProps) {
  const risk = riskInfo(c.level)
  const units = useUnits()
  const w = c.weather
  return (
    <Popup
      longitude={c.lon}
      latitude={c.lat}
      onClose={onClose}
      closeOnClick={false}
      maxWidth="280px"
      offset={12}
      className="map-popup"
    >
      <div className="checkpoint-popup">
        <p className="checkpoint-popup__eyebrow">
          Route {routeId} · {units.position(c.mile)}
        </p>
        <p className="checkpoint-popup__eta">Truck arrives {formatDayTime(c.eta)}</p>
        <span className="risk-chip" style={{ '--chip': risk.color } as CSSProperties}>
          {risk.label}
        </span>
        <p className="checkpoint-popup__why">{explainCheckpoint(c, loadLb, units)}</p>
        <dl className="checkpoint-popup__weather">
          <dt>Conditions</dt>
          <dd>
            {w.summary}, {units.temperature(w.temp_f)}
          </dd>
          <dt>Wind</dt>
          <dd>
            {units.speed(w.wind_mph, 1)}, gusts {units.speed(w.gust_mph)}
          </dd>
          <dt>Rain</dt>
          <dd>{units.rate(w.rain_in_hr)}</dd>
          <dt>Snow</dt>
          <dd>{units.rate(w.snow_in_hr)}</dd>
        </dl>
      </div>
    </Popup>
  )
}

/** One-line hover hint; the click popup has the details. */
export function CheckpointTooltip({ checkpoint: c }: { checkpoint: Checkpoint }) {
  const units = useUnits()
  const at = units.position(c.mile)
  return (
    <Popup
      longitude={c.lon}
      latitude={c.lat}
      closeButton={false}
      closeOnClick={false}
      offset={10}
      className="map-tooltip"
    >
      {at.charAt(0).toUpperCase() + at.slice(1)} · {formatDayTime(c.eta)} ·{' '}
      {riskInfo(c.level).label}
    </Popup>
  )
}
