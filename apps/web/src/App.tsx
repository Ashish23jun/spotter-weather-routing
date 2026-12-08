import type { PlanRequest } from '@spotter/api-client'
import { useState } from 'react'

import { MapView } from './features/map/MapView'
import { StyleSwitcher } from './features/map/StyleSwitcher'
import { PlannerPanel } from './features/planner/PlannerPanel'
import { usePlan } from './features/planner/queries'
import { useSelection } from './features/selection/context'
import { SelectionProvider } from './features/selection/SelectionProvider'
import { DEFAULT_MAP_STYLE, type MapStyleId } from './lib/mapStyles'

export function App() {
  return (
    <SelectionProvider>
      <Workspace />
    </SelectionProvider>
  )
}

function Workspace() {
  const [styleId, setStyleId] = useState<MapStyleId>(DEFAULT_MAP_STYLE)
  const [request, setRequest] = useState<PlanRequest | null>(null)
  const { select } = useSelection()
  // Same query as the panel's (same key), so this shares its result instead of refetching.
  const plan = usePlan(request)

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
            select(null) // each new plan opens on its recommended route
          }}
        />
      </aside>
      <main className="map-area">
        <MapView styleId={styleId} plan={plan.isFetching ? undefined : plan.data} />
        <StyleSwitcher value={styleId} onChange={setStyleId} />
      </main>
    </div>
  )
}
