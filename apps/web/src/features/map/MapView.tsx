import 'maplibre-gl/dist/maplibre-gl.css'
import '../../lib/maplibre'
import type { Checkpoint, PlanResponse } from '@spotter/api-client'
import { useEffect, useMemo, useRef, useState } from 'react'
import {
  Map,
  type MapLayerMouseEvent,
  type MapRef,
  NavigationControl,
  ScaleControl,
} from 'react-map-gl/maplibre'

import { currentLocation, locationAlreadyAllowed } from '../../lib/geolocation'
import { type MapStyleId, isBusyStyle } from '../../lib/mapStyles'
import { useUnits } from '../../lib/units'
import type { HeatmapField } from '../heatmap/heatmap'
import { HeatmapLayers } from '../heatmap/HeatmapLayers'
import { TruckMarker } from '../playback/TruckMarker'
import { useSelection } from '../selection/context'
import { type PlaceField, type PlaceValue, type Point, useTripDraft } from '../trip/context'
import { useSetPlaceAt } from '../trip/naming'
import { selectedRoute } from '../planner/selection'
import { CheckpointPopup, CheckpointTooltip } from './CheckpointPopup'
import { checkpointKey, planGeoJson } from './geojson'
import { Legend } from './Legend'
import { INTERACTIVE_LAYERS } from './layerStyle'
import { PlanLayers } from './PlanLayers'
import { PlaceMarkers } from './PlaceMarkers'
import { PlanMarkers } from './PlanMarkers'
import { useMapStyle } from './useMapStyle'
import './map.css'

/** The whole world (design doc D-11); the map moves to the user once they share their location. */
const INITIAL_VIEW = { longitude: -30, latitude: 30, zoom: 1.4 }
/** The data behind the routes, risk and place search, credited next to the map's own (§9). */
const DATA_ATTRIBUTION = [
  'Weather <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">Open-Meteo</a>',
  'Routes <a href="https://valhalla.github.io/valhalla/" target="_blank" rel="noreferrer">Valhalla</a>, <a href="https://project-osrm.org/" target="_blank" rel="noreferrer">OSRM</a>',
  'Search <a href="https://photon.komoot.io/" target="_blank" rel="noreferrer">Photon</a>, <a href="https://www.geoapify.com/" target="_blank" rel="noreferrer">Geoapify</a>',
]
/** How close to come to a single place (a city with its surroundings). */
const PLACE_ZOOM = 9
/** Below this zoom the view is a continent or more: its centre says nothing about "nearby". */
const NEARBY_MIN_ZOOM = 4
/** Room for the style switcher (top) and the timeline (bottom) when fitting a plan. */
const FIT_PADDING = { top: 72, bottom: 120, left: 56, right: 64 }
/** At most this share of the map's height goes to insets, so a short screen still fits a plan. */
const MAX_INSET_SHARE = 0.7

/** Map space covered by overlays (the phone's top bar and sheet), in px. */
export interface MapInsets {
  top: number
  bottom: number
}

/** Fit padding that keeps clear of overlays, scaled down on screens too short for all of it. */
function fitPadding(map: MapRef | null, insets: MapInsets | undefined) {
  if (!insets) return FIT_PADDING
  const height = map?.getContainer().clientHeight ?? 0
  const scale = Math.min(1, (height * MAX_INSET_SHARE) / (insets.top + insets.bottom || 1))
  return {
    ...FIT_PADDING,
    top: Math.round(insets.top * scale),
    bottom: Math.round(insets.bottom * scale),
  }
}

interface MapViewProps {
  styleId: MapStyleId
  plan: PlanResponse | undefined
  heatmap: { field: HeatmapField | null; visible: boolean }
  /** A pin was dragged to a new place (the workspace re-plans a shown trip). */
  onPlaceMoved?: (field: PlaceField, place: PlaceValue) => void
  /** Overlays covering part of the map: plans and checkpoints are shown clear of them. */
  insets?: MapInsets
}

const FIELD_NAMES: Record<PlaceField, string> = { origin: 'start', destination: 'destination' }

function boundsOf(points: Point[]): [[number, number], [number, number]] {
  const lons = points.map((p) => p.lon)
  const lats = points.map((p) => p.lat)
  return [
    [Math.min(...lons), Math.min(...lats)],
    [Math.max(...lons), Math.max(...lats)],
  ]
}

type Hover = { kind: 'checkpoint'; key: string } | { kind: 'route'; route: string } | null

/** `unsupported`: no map at all (no WebGL). `basemap`: the style or its tiles failed to load. */
type Failure = 'unsupported' | 'basemap' | null

export function MapView({ styleId, plan, heatmap, onPlaceMoved, insets }: MapViewProps) {
  const mapRef = useRef<MapRef>(null)
  const { selectedId, select, focus, setFocus } = useSelection()
  const draft = useTripDraft()
  const { picking, setPicking } = draft
  const setPlaceAt = useSetPlaceAt()
  const units = useUnits()
  const [hover, setHover] = useState<Hover>(null)
  const [failure, setFailure] = useState<Failure>(null)
  // Bumped by "Try again": a new key builds a new map.
  const [attempt, setAttempt] = useState(0)
  // The last style that finished rendering. Errors while the selected style hasn't yet mean
  // the base map is missing; later ones are single tiles MapLibre fetches again on the next move.
  const renderedStyle = useRef<MapStyleId | null>(null)
  // The style, with its labels in the user's language. Until the first arrives the map is blank.
  const style = useMapStyle(styleId)
  const basemapFailed = failure === 'basemap' || style.isError

  const geo = useMemo(() => (plan ? planGeoJson(plan) : null), [plan])
  const checkpoints = useMemo(() => {
    const byKey = new globalThis.Map<string, { route: string; checkpoint: Checkpoint }>()
    for (const route of plan?.routes ?? [])
      for (const c of route.checkpoints)
        byKey.set(checkpointKey(route.id, c.seq), { route: route.id, checkpoint: c })
    return byKey
  }, [plan])

  const activeId = plan ? selectedRoute(plan, selectedId) : ''
  const active = plan?.routes.find((r) => r.id === activeId)
  const focusKey = focus && focus.route === activeId ? checkpointKey(focus.route, focus.seq) : null
  const focused = focusKey ? checkpoints.get(focusKey) : undefined
  const hoverKey = hover?.kind === 'checkpoint' ? hover.key : null
  const hovered = hoverKey && hoverKey !== focusKey ? checkpoints.get(hoverKey) : undefined

  // A new plan: frame all its routes. (A map that loads after the plan does so in onLoad.)
  // Insets are read when a plan arrives, not followed: the sheet moving must not move the map.
  const insetsRef = useRef(insets)
  useEffect(() => {
    insetsRef.current = insets
  }, [insets])
  useEffect(() => {
    const map = mapRef.current
    if (geo)
      map?.fitBounds(geo.bounds, { padding: fitPadding(map, insetsRef.current), duration: 900 })
  }, [geo])

  // Places set before there is a plan (typed, located, picked): show them, unless already in view.
  const draftPoints = useMemo(
    () => [draft.origin.point, draft.destination.point].filter((p): p is Point => p !== undefined),
    [draft.origin.point, draft.destination.point],
  )
  useEffect(() => {
    const map = mapRef.current
    if (!map || geo || draftPoints.length === 0) return
    const view = map.getBounds()
    const close = map.getZoom() >= NEARBY_MIN_ZOOM
    if (close && draftPoints.every((p) => view.contains([p.lon, p.lat]))) return
    if (draftPoints.length === 1) {
      const [p] = draftPoints as [Point]
      map.flyTo({
        center: [p.lon, p.lat],
        zoom: Math.max(map.getZoom(), PLACE_ZOOM),
        duration: 900,
      })
    } else {
      map.fitBounds(boundsOf(draftPoints), {
        padding: fitPadding(map, insetsRef.current),
        duration: 900,
        maxZoom: 12,
      })
    }
  }, [draftPoints, geo])

  // Picking a place on the map: Escape gives up.
  useEffect(() => {
    if (!picking) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setPicking(null)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [picking, setPicking])

  async function movePlace(field: PlaceField, point: Point) {
    const place = await setPlaceAt(field, point)
    onPlaceMoved?.(field, place)
  }

  // A checkpoint picked in the table: bring it into view if it is off screen or under an overlay.
  useEffect(() => {
    const map = mapRef.current
    if (!map || !focused) return
    const { lon, lat } = focused.checkpoint
    const { top = 0, bottom = 0 } = insetsRef.current ?? {}
    const at = map.project([lon, lat])
    const { clientWidth: width, clientHeight: height } = map.getContainer()
    const clear = at.x >= 0 && at.x <= width && at.y >= top && at.y <= height - bottom
    // `offset` centres it in the uncovered band between the overlays.
    if (!clear) map.easeTo({ center: [lon, lat], offset: [0, (top - bottom) / 2], duration: 600 })
  }, [focused])

  function featureAt(event: MapLayerMouseEvent): Hover {
    const feature = event.features?.[0]
    const props = feature?.properties as { key?: string; route?: string } | undefined
    if (feature?.layer.id === 'checkpoints' && props?.key)
      return { kind: 'checkpoint', key: props.key }
    if (feature?.layer.id === 'route-hit' && props?.route)
      return { kind: 'route', route: props.route }
    return null
  }

  function onClick(event: MapLayerMouseEvent) {
    if (picking) {
      void setPlaceAt(picking, { lat: event.lngLat.lat, lon: event.lngLat.lng })
      setPicking(null)
      return
    }
    const hit = featureAt(event)
    if (hit?.kind === 'checkpoint') {
      const found = checkpoints.get(hit.key)
      if (found) setFocus({ route: found.route, seq: found.checkpoint.seq })
    } else if (hit?.kind === 'route') {
      select(hit.route)
    } else {
      setFocus(null)
    }
  }

  if (failure === 'unsupported')
    return (
      <div className="map-fallback" role="alert">
        <p>
          <strong>This browser can't show the map</strong> (WebGL is unavailable or turned off). The
          recommendation, routes and checkpoints are all in the planner.
        </p>
      </div>
    )

  return (
    <Map
      key={attempt}
      ref={mapRef}
      initialViewState={INITIAL_VIEW}
      mapStyle={style.data?.style}
      style={{ width: '100%', height: '100%' }}
      attributionControl={{ compact: true, customAttribution: DATA_ATTRIBUTION }}
      dragRotate={false}
      pitchWithRotate={false}
      interactiveLayerIds={geo ? INTERACTIVE_LAYERS : []}
      cursor={picking ? 'crosshair' : hover ? 'pointer' : 'grab'}
      onMouseMove={(e) => {
        const next = featureAt(e)
        // Mouse moves fire constantly; re-render only when the hovered feature changes.
        setHover((prev) => (JSON.stringify(prev) === JSON.stringify(next) ? prev : next))
      }}
      onMouseLeave={() => setHover(null)}
      onClick={onClick}
      // Idle: everything for the current style has rendered. (A style switch is applied as a
      // diff, which fires no `style.load`, so that event can't be used here.)
      onIdle={() => {
        if (style.data?.id === styleId) renderedStyle.current = styleId
      }}
      onMoveEnd={(e) => {
        const { lng, lat } = e.target.getCenter()
        draft.setViewCenter(e.target.getZoom() >= NEARBY_MIN_ZOOM ? { lat, lon: lng } : null)
      }}
      onLoad={(e) => {
        const map = e.target
        if (geo)
          map.fitBounds(geo.bounds, { padding: fitPadding(mapRef.current, insets), duration: 0 })
        // Allowed on an earlier visit: use it without asking again, and start the map there.
        void locationAlreadyAllowed()
          .then((allowed) => (allowed ? currentLocation() : null))
          .then((location) => {
            if (!location) return
            draft.setUserLocation(location)
            if (!geo && draftPoints.length === 0)
              map.flyTo({ center: [location.lon, location.lat], zoom: PLACE_ZOOM, duration: 1200 })
          })
          .catch(() => {}) // a silent attempt: the "My location" button reports problems
      }}
      onError={(e) => {
        if (!e.target)
          setFailure('unsupported') // the map could not be created at all
        else if (renderedStyle.current !== styleId) setFailure('basemap')
      }}
    >
      <NavigationControl position="top-right" showCompass={false} />
      <PlaceMarkers
        origin={draft.origin}
        destination={draft.destination}
        plan={plan}
        userLocation={draft.userLocation}
        onMove={(field, point) => void movePlace(field, point)}
      />
      {picking && (
        <div className="map-pick">
          <output>Tap the map to set the {FIELD_NAMES[picking]}.</output>
          <button type="button" onClick={() => setPicking(null)}>
            Cancel
          </button>
        </div>
      )}
      <ScaleControl position="bottom-right" unit={units.system} />

      {geo && plan && active && (
        <>
          {/* First, so its layers sit under the routes (design doc §12.3). */}
          <HeatmapLayers field={heatmap.field} visible={heatmap.visible} />
          <PlanLayers
            geo={geo}
            selectedId={activeId}
            hoveredRoute={hover?.kind === 'route' && hover.route !== activeId ? hover.route : null}
            highlighted={[focusKey, hoverKey].filter((k): k is string => k !== null)}
            busyStyle={isBusyStyle(styleId)}
          />
          <PlanMarkers plan={plan} selected={active} onSelectRoute={select} />
          <TruckMarker route={active} departure={plan.departure} />
          {focused && (
            <CheckpointPopup
              routeId={focused.route}
              checkpoint={focused.checkpoint}
              loadLb={plan.load_lb}
              onClose={() => setFocus(null)}
            />
          )}
          {hovered && <CheckpointTooltip checkpoint={hovered.checkpoint} />}
        </>
      )}
      {basemapFailed && (
        <div className="map-notice" role="alert">
          <span>The base map couldn't load. Check your connection; the planner still works.</span>
          <button
            type="button"
            onClick={() => {
              setFailure(null)
              if (style.isError) void style.refetch()
              setAttempt((a) => a + 1)
            }}
          >
            Try again
          </button>
        </div>
      )}
      {geo && <Legend heatmap={heatmap.visible && heatmap.field !== null} />}
    </Map>
  )
}
