import type { PlanRequest, PlanResponse } from '@spotter/api-client'
import { useEffect, useMemo, useRef, useState } from 'react'

import { heatmapField } from './features/heatmap/heatmap'
import { useHeatmap } from './features/heatmap/queries'
import { LazyMapView } from './features/map/LazyMapView'
import type { MapInsets } from './features/map/MapView'
import { StyleSwitcher } from './features/map/StyleSwitcher'
import { BottomSheet, type SheetSnap } from './features/phone/BottomSheet'
import { PhoneBar } from './features/phone/PhoneBar'
import { usePhoneScreen } from './features/phone/usePhoneScreen'
import { timelineRange, usePlaybackControls } from './features/playback/context'
import { PlaybackProvider } from './features/playback/PlaybackProvider'
import { type HeatmapStatus, TimelineBar } from './features/playback/TimelineBar'
import { PlannerPanel, PlanOutput } from './features/planner/PlannerPanel'
import { tripDetails } from './features/planner/tripDetails'
import { usePlan } from './features/planner/queries'
import { selectedRoute } from './features/planner/selection'
import { UnitSwitch } from './features/planner/UnitSwitch'
import { useSelection } from './features/selection/context'
import { SelectionProvider } from './features/selection/SelectionProvider'
import { type PlaceField, useTripDraft } from './features/trip/context'
import { TripDraftProvider } from './features/trip/TripDraftProvider'
import { useIsPhone } from './hooks/useMediaQuery'
import { DEFAULT_MAP_STYLE, type MapStyleId } from './lib/mapStyles'
import { useUnits } from './lib/units'
import './features/phone/phone.css'

/**
 * What covers the phone's map: the top bar, style switcher and legend above; the timeline and
 * the sheet's smallest height below. Plans are framed in the space between (design doc §12.2).
 */
const PHONE_INSETS: MapInsets = { top: 168, bottom: 290 }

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
  const { selectedId, select, focus } = useSelection()
  const { reset, play, setRange } = usePlaybackControls()
  const { setPlace, picking, origin, destination } = useTripDraft()
  const units = useUnits()
  // Same query as the panel's (same key), so this shares its result instead of refetching.
  const plan = usePlan(request)
  const shown = plan.isFetching ? undefined : plan.data

  // Phones: the form and the map each fill the screen; the results sit in a sheet on the map.
  const isPhone = useIsPhone()
  const phone = usePhoneScreen()
  // The request sent from the phone's form, and the last one whose map was opened.
  const [submitted, setSubmitted] = useState<PlanRequest | null>(null)
  const opened = useRef<PlanRequest | null>(null)
  const onMapScreen = isPhone && phone.screen === 'map'
  const mapInView = !isPhone || onMapScreen || picking !== null

  const heatmap = useHeatmap(shown, heatmapOn)
  const field = useMemo(
    () => (heatmap.data && shown ? heatmapField(heatmap.data, shown.departure) : null),
    [heatmap.data, shown],
  )
  const route = shown?.routes.find((r) => r.id === selectedRoute(shown, selectedId))

  // The timeline marks the selected truck's arrival, and runs to it if later than the heatmap's
  // 48 hours.
  const { end, arrive } = timelineRange(route)
  useEffect(() => setRange({ end, arrive }), [end, arrive, setRange])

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

  // Phones: a plan sent from the form opens the map once it succeeds, once per submit. A failure
  // stays on the form, where its message is shown next to the field or under the form.
  const { showMap } = phone
  const ready = isPhone && submitted !== null && submitted === request && plan.isSuccess
  useEffect(() => {
    if (!ready || plan.isFetching || opened.current === submitted) return
    opened.current = submitted
    showMap() // adds a history entry: the browser's back button returns to the form
  }, [ready, plan.isFetching, submitted, showMap])

  // The sheet's height belongs to one request and one picked checkpoint: each plan (even the
  // same trip again) opens on its verdict, and picking a checkpoint shrinks the sheet so the
  // map shows it.
  const focusKey = focus ? `${focus.route}:${focus.seq}` : null
  const [sheetState, setSheetState] = useState<{
    snap: SheetSnap
    request: PlanRequest | null
    focusKey: string | null
  }>({ snap: 'peek', request: null, focusKey: null })
  const sheet: SheetSnap =
    sheetState.request === request && (focusKey === null || focusKey === sheetState.focusKey)
      ? sheetState.snap
      : 'peek'
  const setSheet = (snap: SheetSnap) => setSheetState({ snap, request, focusKey })

  function planTrip(next: PlanRequest) {
    setRequest(next)
    select(null) // each new plan opens on its recommended route
    reset() // and at its departure
  }

  function watchWeather() {
    setHeatmapOn(true)
    setSheet('peek')
    play({ throughEnd: true }) // the weather's next 48 hours, not only until the truck arrives
  }

  function heatmapStatus(p: PlanResponse): HeatmapStatus {
    if (!p.heatmap_grid) return 'unavailable'
    if (!heatmapOn) return 'off'
    if (heatmap.isError) return 'error'
    return field ? 'ready' : 'loading'
  }

  const tripTitle = shown
    ? `${shown.origin.label} → ${shown.destination.label}`
    : `${origin.text} → ${destination.text}`

  return (
    <div
      className={`app${isPhone ? ' is-phone' : ''}`}
      data-screen={isPhone ? (mapInView ? 'map' : 'form') : undefined}
    >
      <aside className="panel" aria-label="Trip planner" hidden={isPhone && mapInView}>
        <header className="panel__header">
          <div>
            <h1>Weather-Aware Truck Routing</h1>
            <p>Pick the safest route by weather, load weight and travel time.</p>
          </div>
          <UnitSwitch />
        </header>
        <PlannerPanel
          request={request}
          layout={isPhone ? 'form' : 'full'}
          onRequest={(next) => {
            planTrip(next)
            if (isPhone) setSubmitted(next)
          }}
          onWatchWeather={watchWeather}
        />
      </aside>
      <main
        className={[
          'map-area',
          shown && route && 'has-timeline',
          onMapScreen && 'has-phone-bar',
          onMapScreen && sheet !== 'peek' && 'sheet-open',
        ]
          .filter(Boolean)
          .join(' ')}
        // Behind the phone's form screen: out of reach of the keyboard and screen readers.
        inert={!mapInView}
      >
        <LazyMapView
          styleId={styleId}
          plan={shown}
          heatmap={{ field, visible: heatmapOn }}
          insets={isPhone ? PHONE_INSETS : undefined}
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
        {onMapScreen && picking === null && (
          <PhoneBar
            title={tripTitle}
            detail={shown && tripDetails(shown, units)}
            onBack={phone.showForm}
          />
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
        {onMapScreen && picking === null && (
          <BottomSheet snap={sheet} onSnap={setSheet} label="Routes and checkpoints">
            <PlanOutput
              request={request}
              onWatchWeather={watchWeather}
              fieldErrors
              summaryAt="end"
            />
          </BottomSheet>
        )}
      </main>
    </div>
  )
}
