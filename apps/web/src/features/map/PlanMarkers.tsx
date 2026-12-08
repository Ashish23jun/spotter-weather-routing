import type { PlanResponse, Route } from '@spotter/api-client'
import { useMemo } from 'react'
import { Marker } from 'react-map-gl/maplibre'

import { formatDayTime, formatDuration } from '../../lib/format'
import { labelPositions } from './geojson'

interface PlanMarkersProps {
  plan: PlanResponse
  selected: Route
  onSelectRoute: (routeId: string) => void
}

/**
 * The few point features that need text: route letters, origin and destination, and HOS
 * stops. HTML markers keep them crisp on every base style without depending on its fonts.
 * Pins and stops are decorative for screen readers: the planner panel lists the same facts.
 */
export function PlanMarkers({ plan, selected, onSelectRoute }: PlanMarkersProps) {
  const labels = useMemo(() => labelPositions(plan.routes), [plan])
  return (
    <>
      {plan.routes.map((route) => {
        const [lon, lat] = labels[route.id] ?? [
          route.geometry[0]?.[0] ?? 0,
          route.geometry[0]?.[1] ?? 0,
        ]
        const isSelected = route.id === selected.id
        return (
          <Marker
            key={route.id}
            longitude={lon}
            latitude={lat}
            style={{ zIndex: isSelected ? 3 : 2 }}
          >
            <button
              type="button"
              className={`map-route-label${isSelected ? ' is-selected' : ''}`}
              onClick={() => onSelectRoute(route.id)}
              aria-pressed={isSelected}
              aria-label={`Route ${route.id}${route.recommended ? ', recommended' : ''}`}
            >
              {route.id}
              {route.recommended && <span aria-hidden="true">★</span>}
            </button>
          </Marker>
        )
      })}

      {selected.stops.map((stop) => {
        const minutes = (Date.parse(stop.end) - Date.parse(stop.start)) / 60_000
        const label = `${stop.type === 'break' ? 'Break' : 'Rest'} at mile ${Math.round(stop.mile)}, ${formatDayTime(stop.start)} to ${formatDayTime(stop.end)}`
        return (
          <Marker key={stop.start} longitude={stop.lon} latitude={stop.lat} style={{ zIndex: 1 }}>
            <span className={`map-stop map-stop--${stop.type}`} title={label} aria-hidden="true">
              {formatDuration(minutes * 60, { compact: true })}
            </span>
          </Marker>
        )
      })}

      <Marker longitude={plan.origin.lon} latitude={plan.origin.lat} style={{ zIndex: 4 }}>
        <span
          className="map-pin map-pin--origin"
          title={`Start: ${plan.origin.label}`}
          aria-hidden="true"
        />
      </Marker>
      <Marker
        longitude={plan.destination.lon}
        latitude={plan.destination.lat}
        style={{ zIndex: 4 }}
      >
        <span
          className="map-pin map-pin--destination"
          title={`Destination: ${plan.destination.label}`}
          aria-hidden="true"
        />
      </Marker>
    </>
  )
}
