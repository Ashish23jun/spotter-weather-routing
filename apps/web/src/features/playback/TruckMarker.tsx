import type { Route } from '@spotter/api-client'
import { useMemo } from 'react'
import { Marker } from 'react-map-gl/maplibre'

import { usePlayback } from './context'
import { routeClock, truckAt } from './truck'
import './playback.css'

interface TruckMarkerProps {
  route: Route
  departure: string
}

/**
 * The selected route's truck at the slider time. Hidden at departure, where it would cover
 * the origin pin; the slider readout describes the same position in words.
 */
export function TruckMarker({ route, departure }: TruckMarkerProps) {
  const { hours } = usePlayback()
  const clock = useMemo(() => routeClock(route, departure), [route, departure])
  if (hours <= 0) return null
  const truck = truckAt(clock, hours * 3600)
  const [longitude, latitude] = truck.position
  return (
    <Marker longitude={longitude} latitude={latitude} style={{ zIndex: 5 }}>
      <span
        className={`map-truck${truck.status.kind === 'driving' ? '' : ' is-stopped'}`}
        aria-hidden="true"
      >
        <svg viewBox="0 0 24 24" width="16" height="16" focusable="false">
          <path
            fill="currentColor"
            d="M3 6h11v9H3zM14 9h4l3 3.5V15h-7zM6.5 18.5a1.75 1.75 0 1 0 0-3.5 1.75 1.75 0 0 0 0 3.5zm11 0a1.75 1.75 0 1 0 0-3.5 1.75 1.75 0 0 0 0 3.5z"
          />
        </svg>
      </span>
    </Marker>
  )
}
