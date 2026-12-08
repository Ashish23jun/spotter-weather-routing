import { useState } from 'react'

import { MapView } from './features/map/MapView'
import { StyleSwitcher } from './features/map/StyleSwitcher'
import { DEFAULT_MAP_STYLE, type MapStyleId } from './lib/mapStyles'

export function App() {
  const [styleId, setStyleId] = useState<MapStyleId>(DEFAULT_MAP_STYLE)

  return (
    <div className="app">
      <aside className="panel" aria-label="Trip planner">
        <header className="panel__header">
          <h1>Weather-Aware Truck Routing</h1>
          <p>Pick the safest route by weather, load weight and travel time.</p>
        </header>
        {/* Trip form and route cards arrive in M3. */}
      </aside>
      <main className="map-area">
        <MapView styleId={styleId} />
        <StyleSwitcher value={styleId} onChange={setStyleId} />
      </main>
    </div>
  )
}
