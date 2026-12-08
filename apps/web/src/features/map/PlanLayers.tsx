import type { ExpressionSpecification } from 'maplibre-gl'
import { Layer, Source } from 'react-map-gl/maplibre'

import type { PlanGeoJson } from './geojson'
import { INACTIVE_COLOR, RISK_COLOR } from './layerStyle'

interface PlanLayersProps {
  geo: PlanGeoJson
  selectedId: string
  hoveredRoute: string | null
  /** Checkpoint keys to ring (hovered and focused). */
  highlighted: readonly string[]
  /** Liberty and Bright draw roads in yellow/orange: give overlays a stronger casing. */
  busyStyle: boolean
}

/**
 * Routes, risk segments and checkpoints. The data is set once per plan; selection and hover
 * only change filters and paint (design doc §12.3, technique 1).
 */
export function PlanLayers({
  geo,
  selectedId,
  hoveredRoute,
  highlighted,
  busyStyle,
}: PlanLayersProps) {
  const isSelected: ExpressionSpecification = ['==', ['get', 'route'], selectedId]
  const isHovered: ExpressionSpecification = ['==', ['get', 'route'], hoveredRoute ?? '']
  const casing = busyStyle ? 3 : 2

  return (
    <>
      <Source id="routes" type="geojson" data={geo.routes}>
        <Layer
          id="routes-casing"
          type="line"
          layout={{ 'line-join': 'round', 'line-cap': 'round' }}
          paint={{
            'line-color': '#ffffff',
            'line-width': ['case', isSelected, 6 + 2 * casing, 4 + 2 * casing],
            'line-opacity': 0.95,
          }}
        />
        <Layer
          id="routes-inactive"
          type="line"
          filter={['!', isSelected]}
          layout={{ 'line-join': 'round', 'line-cap': 'round' }}
          paint={{
            'line-color': INACTIVE_COLOR,
            'line-width': ['case', isHovered, 5, 4],
            'line-opacity': ['case', isHovered, 0.95, 0.6],
          }}
        />
      </Source>

      <Source id="risk-segments" type="geojson" data={geo.segments}>
        <Layer
          id="risk-segments"
          type="line"
          filter={isSelected}
          layout={{ 'line-join': 'round', 'line-cap': 'round' }}
          paint={{ 'line-color': RISK_COLOR, 'line-width': 6 }}
        />
      </Source>

      {/* Invisible, wide copy of every route: an easy click target to select it. */}
      <Source id="route-hit" type="geojson" data={geo.routes}>
        <Layer id="route-hit" type="line" paint={{ 'line-width': 18, 'line-opacity': 0 }} />
      </Source>

      <Source id="checkpoints" type="geojson" data={geo.checkpoints}>
        <Layer
          id="checkpoints"
          type="circle"
          filter={isSelected}
          paint={{
            'circle-color': RISK_COLOR,
            'circle-radius': ['interpolate', ['linear'], ['zoom'], 4, 3, 8, 5, 12, 7],
            'circle-stroke-color': '#ffffff',
            'circle-stroke-width': 1.5,
          }}
        />
        <Layer
          id="checkpoints-highlight"
          type="circle"
          filter={['in', ['get', 'key'], ['literal', [...highlighted]]]}
          paint={{
            'circle-color': RISK_COLOR,
            'circle-radius': ['interpolate', ['linear'], ['zoom'], 4, 6, 8, 8, 12, 10],
            'circle-stroke-color': '#0f172a',
            'circle-stroke-width': 2.5,
          }}
        />
      </Source>
    </>
  )
}
