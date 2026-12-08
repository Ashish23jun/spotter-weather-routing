import type { PlanResponse } from '@spotter/api-client'
import { Marker, type MarkerDragEvent } from 'react-map-gl/maplibre'

import type { UserLocation } from '../../lib/geolocation'
import type { PlaceField, PlaceValue, Point } from '../trip/context'

interface PlaceMarkersProps {
  origin: PlaceValue
  destination: PlaceValue
  /** The shown plan: its resolved places stand in for ones typed as free text. */
  plan: PlanResponse | undefined
  userLocation: UserLocation | null
  /** A pin was dragged to `point` (design doc §12.2: dragging re-plans the trip). */
  onMove: (field: PlaceField, point: Point) => void
}

const TITLES: Record<PlaceField, string> = { origin: 'Start', destination: 'Destination' }

/**
 * The trip's start and end pins, draggable like a ride-hailing app's, and the user's own
 * location. The pins are hidden from screen readers: the form holds the same places as text
 * and is how a keyboard user changes them.
 */
export function PlaceMarkers({
  origin,
  destination,
  plan,
  userLocation,
  onMove,
}: PlaceMarkersProps) {
  const pins: [PlaceField, PlaceValue, Point | undefined][] = [
    ['origin', origin, origin.point ?? plan?.origin],
    ['destination', destination, destination.point ?? plan?.destination],
  ]
  return (
    <>
      {userLocation && (
        <Marker longitude={userLocation.lon} latitude={userLocation.lat} style={{ zIndex: 0 }}>
          <span className="map-you" title="Your location" aria-hidden="true" />
        </Marker>
      )}
      {pins.map(([field, value, point]) =>
        point ? (
          <Marker
            key={field}
            longitude={point.lon}
            latitude={point.lat}
            draggable
            onDragEnd={(e: MarkerDragEvent) =>
              onMove(field, { lat: e.lngLat.lat, lon: e.lngLat.lng })
            }
            style={{ zIndex: 4 }}
          >
            <span
              className={`map-pin map-pin--${field}`}
              title={`${TITLES[field]}: ${value.text || (field === 'origin' ? plan?.origin.label : plan?.destination.label) || ''}. Drag to move.`}
              aria-hidden="true"
            />
          </Marker>
        ) : null,
      )}
    </>
  )
}
