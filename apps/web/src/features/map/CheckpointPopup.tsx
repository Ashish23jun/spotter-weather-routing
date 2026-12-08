import type { Checkpoint } from '@spotter/api-client'
import type { CSSProperties } from 'react'
import { Popup } from 'react-map-gl/maplibre'

import { formatDayTime } from '../../lib/format'
import { explainCheckpoint, riskInfo } from '../../lib/risk'

interface CheckpointPopupProps {
  routeId: string
  checkpoint: Checkpoint
  loadLb: number
  onClose: () => void
}

/** Full details for a clicked checkpoint (FR-4, FR-5). */
export function CheckpointPopup({ routeId, checkpoint: c, loadLb, onClose }: CheckpointPopupProps) {
  const risk = riskInfo(c.level)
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
          Route {routeId} · mile {Math.round(c.mile)}
        </p>
        <p className="checkpoint-popup__eta">Truck arrives {formatDayTime(c.eta)}</p>
        <span className="risk-chip" style={{ '--chip': risk.color } as CSSProperties}>
          {risk.label}
        </span>
        <p className="checkpoint-popup__why">{explainCheckpoint(c, loadLb)}</p>
        <dl className="checkpoint-popup__weather">
          <dt>Conditions</dt>
          <dd>
            {w.summary}, {Math.round(w.temp_f)}°F
          </dd>
          <dt>Wind</dt>
          <dd>
            {w.wind_mph.toFixed(1)} mph, gusts {w.gust_mph.toFixed(0)}
          </dd>
          <dt>Rain</dt>
          <dd>{w.rain_in_hr.toFixed(2)} in/hr</dd>
          <dt>Snow</dt>
          <dd>{w.snow_in_hr.toFixed(2)} in/hr</dd>
        </dl>
      </div>
    </Popup>
  )
}

/** One-line hover hint; the click popup has the details. */
export function CheckpointTooltip({ checkpoint: c }: { checkpoint: Checkpoint }) {
  return (
    <Popup
      longitude={c.lon}
      latitude={c.lat}
      closeButton={false}
      closeOnClick={false}
      offset={10}
      className="map-tooltip"
    >
      Mile {Math.round(c.mile)} · {formatDayTime(c.eta)} · {riskInfo(c.level).label}
    </Popup>
  )
}
