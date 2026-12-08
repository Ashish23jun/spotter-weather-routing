import type { PlanRequest } from '@spotter/api-client'
import { useState } from 'react'

import { MapView } from './features/map/MapView'
import { StyleSwitcher } from './features/map/StyleSwitcher'
import { PlannerPanel } from './features/planner/PlannerPanel'
import { DEFAULT_MAP_STYLE, type MapStyleId } from './lib/mapStyles'

export function App() {
  const [styleId, setStyleId] = useState<MapStyleId>(DEFAULT_MAP_STYLE)
  const [request, setRequest] = useState<PlanRequest | null>(null)
  // The user's route pick; reset on each new plan so the recommended route shows first.
  const [selectedId, setSelectedId] = useState<string | null>(null)

  return (
    <div className="app">
      <aside className="panel" aria-label="Trip planner">
        <header className="panel__header">
          <h1>Weather-Aware Truck Routing</h1>
          <p>Pick the safest route by weather, load weight and travel time.</p>
        </header>
        <PlannerPanel
          request={request}
          onRequest={(next) => {
            setRequest(next)
            setSelectedId(null)
          }}
          selectedId={selectedId}
          onSelect={setSelectedId}
        />
      </aside>
      <main className="map-area">
        <MapView styleId={styleId} />
        <StyleSwitcher value={styleId} onChange={setStyleId} />
      </main>
    </div>
  )
}
