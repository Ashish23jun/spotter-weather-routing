import { RISK_LEVELS } from '../../lib/risk'

/** Key for the map's colours (design doc §12.6). */
export function Legend() {
  return (
    <section className="map-legend" aria-label="Map legend">
      <h2 className="map-legend__title">Risk on the selected route</h2>
      <ul>
        {RISK_LEVELS.map((r) => (
          <li key={r.key}>
            <span className="map-legend__swatch" style={{ background: r.color }} />
            {r.label}
          </li>
        ))}
        <li>
          <span className="map-legend__swatch map-legend__swatch--other" />
          Other routes
        </li>
      </ul>
    </section>
  )
}
