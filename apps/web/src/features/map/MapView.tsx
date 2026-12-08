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

import { type MapStyleId, isBusyStyle, mapStyleUrl } from '../../lib/mapStyles'
import type { HeatmapField } from '../heatmap/heatmap'
import { HeatmapLayers } from '../heatmap/HeatmapLayers'
import { TruckMarker } from '../playback/TruckMarker'
import { useSelection } from '../selection/context'
import { selectedRoute } from '../planner/selection'
import { CheckpointPopup, CheckpointTooltip } from './CheckpointPopup'
import { checkpointKey, planGeoJson } from './geojson'
import { Legend } from './Legend'
import { INTERACTIVE_LAYERS } from './layerStyle'
import { PlanLayers } from './PlanLayers'
import { PlanMarkers } from './PlanMarkers'
import './map.css'

/** Contiguous US, the service area (design doc D-11). */
const INITIAL_VIEW = { longitude: -96.5, latitude: 38.5, zoom: 3.6 }
/** Room for the style switcher (top) and the timeline (bottom) when fitting a plan. */
const FIT_PADDING = { top: 72, bottom: 120, left: 56, right: 64 }

interface MapViewProps {
  styleId: MapStyleId
  plan: PlanResponse | undefined
  heatmap: { field: HeatmapField | null; visible: boolean }
}

type Hover = { kind: 'checkpoint'; key: string } | { kind: 'route'; route: string } | null

export function MapView({ styleId, plan, heatmap }: MapViewProps) {
  const mapRef = useRef<MapRef>(null)
  const { selectedId, select, focus, setFocus } = useSelection()
  const [hover, setHover] = useState<Hover>(null)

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

  // A new plan: frame all its routes.
  useEffect(() => {
    if (geo) mapRef.current?.fitBounds(geo.bounds, { padding: FIT_PADDING, duration: 900 })
  }, [geo])

  // A checkpoint picked in the table: bring it into view if it is off screen.
  useEffect(() => {
    const map = mapRef.current
    if (!map || !focused) return
    const { lon, lat } = focused.checkpoint
    if (!map.getBounds().contains([lon, lat])) map.easeTo({ center: [lon, lat], duration: 600 })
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

  return (
    <Map
      ref={mapRef}
      initialViewState={INITIAL_VIEW}
      mapStyle={mapStyleUrl(styleId)}
      style={{ width: '100%', height: '100%' }}
      attributionControl={{ compact: true }}
      dragRotate={false}
      pitchWithRotate={false}
      interactiveLayerIds={geo ? INTERACTIVE_LAYERS : []}
      cursor={hover ? 'pointer' : 'grab'}
      onMouseMove={(e) => {
        const next = featureAt(e)
        // Mouse moves fire constantly; re-render only when the hovered feature changes.
        setHover((prev) => (JSON.stringify(prev) === JSON.stringify(next) ? prev : next))
      }}
      onMouseLeave={() => setHover(null)}
      onClick={onClick}
    >
      <NavigationControl position="top-right" showCompass={false} />
      <ScaleControl position="bottom-right" unit="imperial" />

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
      {geo && <Legend heatmap={heatmap.visible && heatmap.field !== null} />}
    </Map>
  )
}
