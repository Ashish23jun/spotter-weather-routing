import type { PlanRequest, PlanResponse } from '@spotter/api-client'
import { useEffect, useMemo, useState } from 'react'

import { heatmapField } from './features/heatmap/heatmap'
import { useHeatmap } from './features/heatmap/queries'
import { LazyMapView } from './features/map/LazyMapView'
import { StyleSwitcher } from './features/map/StyleSwitcher'
import { usePlaybackControls } from './features/playback/context'
import { PlaybackProvider } from './features/playback/PlaybackProvider'
import { type HeatmapStatus, TimelineBar } from './features/playback/TimelineBar'
import { PlannerPanel } from './features/planner/PlannerPanel'
import { usePlan } from './features/planner/queries'
import { selectedRoute } from './features/planner/selection'
import { UnitSwitch } from './features/planner/UnitSwitch'
import { useSelection } from './features/selection/context'
import { SelectionProvider } from './features/selection/SelectionProvider'
import { type PlaceField, useTripDraft } from './features/trip/context'
import { TripDraftProvider } from './features/trip/TripDraftProvider'
import { DEFAULT_MAP_STYLE, type MapStyleId } from './lib/mapStyles'

export function App() {
  return (
    <TripDraftProvider>
      <SelectionProvider>
        <PlaybackProvider>
          <Workspace />
        </PlaybackProvider>
      </SelectionProvider>
    </TripDraftProvider>
  )
}

function Workspace() {
  const [styleId, setStyleId] = useState<MapStyleId>(DEFAULT_MAP_STYLE)
  const [request, setRequest] = useState<PlanRequest | null>(null)
  const [heatmapOn, setHeatmapOn] = useState(false)
  const { selectedId, select } = useSelection()
  const { reset, play } = usePlaybackControls()
  const { setPlace } = useTripDraft()
  // Same query as the panel's (same key), so this shares its result instead of refetching.
  const plan = usePlan(request)
  const shown = plan.isFetching ? undefined : plan.data

  const heatmap = useHeatmap(shown, heatmapOn)
  const field = useMemo(
    () => (heatmap.data && shown ? heatmapField(heatmap.data, shown.departure) : null),
    [heatmap.data, shown],
  )
  const route = shown?.routes.find((r) => r.id === selectedRoute(shown, selectedId))

  // A place typed as free text is resolved by the server: adopt its name and point, so the pin
  // appears and can be dragged. Only while the field still holds the text that was sent.
  useEffect(() => {
    if (!plan.data || !request) return
    for (const which of ['origin', 'destination'] as const) {
      const sent = request[which]
      if (sent.lat !== undefined) continue
      const { label, lat, lon } = plan.data[which]
      setPlace(which, (prev) =>
        !prev.point && prev.text.trim() === (sent.text ?? '')
          ? { text: label, point: { lat, lon } }
          : prev,
      )
    }
  }, [plan.data, request, setPlace])

  function planTrip(next: PlanRequest) {
    setRequest(next)
    select(null) // each new plan opens on its recommended route
    reset() // and at its departure
  }

  function heatmapStatus(p: PlanResponse): HeatmapStatus {
    if (!p.heatmap_grid) return 'unavailable'
    if (!heatmapOn) return 'off'
    if (heatmap.isError) return 'error'
    return field ? 'ready' : 'loading'
  }

  return (
    <div className="app">
      <aside className="panel" aria-label="Trip planner">
        <header className="panel__header">
          <div>
            <h1>Weather-Aware Truck Routing</h1>
            <p>Pick the safest route by weather, load weight and travel time.</p>
          </div>
          <UnitSwitch />
        </header>
        <PlannerPanel
          request={request}
          onRequest={planTrip}
          onWatchWeather={() => {
            setHeatmapOn(true)
            play()
          }}
        />
      </aside>
      <main className={`map-area${shown && route ? ' has-timeline' : ''}`}>
        <LazyMapView
          styleId={styleId}
          plan={shown}
          heatmap={{ field, visible: heatmapOn }}
          onPlaceMoved={(moved: PlaceField, place) => {
            // Dragging a pin of a planned trip plans it again from the new place.
            if (request && place.point)
              planTrip({ ...request, [moved]: { text: place.text, ...place.point } })
          }}
        />
        {plan.isFetching && (
          // The panel announces progress; this is the same message for sighted map users.
          <div className="map-status" aria-hidden="true">
            Planning routes…
          </div>
        )}
        <StyleSwitcher value={styleId} onChange={setStyleId} />
        {shown && route && (
          <TimelineBar
            plan={shown}
            route={route}
            heatmap={{
              status: heatmapStatus(shown),
              error: heatmap.error?.message,
              onToggle: () => {
                // Switching back on after a failure tries again.
                if (!heatmapOn && heatmap.isError) void heatmap.refetch()
                setHeatmapOn(!heatmapOn)
              },
              onRetry: () => void heatmap.refetch(),
            }}
          />
        )}
      </main>
    </div>
  )
}
