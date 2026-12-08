import 'maplibre-gl/dist/maplibre-gl.css'
import '../../lib/maplibre'
import { Map, NavigationControl, ScaleControl } from 'react-map-gl/maplibre'

import { type MapStyleId, mapStyleUrl } from '../../lib/mapStyles'

/** Contiguous US, the service area (design doc D-11). */
const INITIAL_VIEW = { longitude: -96.5, latitude: 38.5, zoom: 3.6 }

interface MapViewProps {
  styleId: MapStyleId
}

export function MapView({ styleId }: MapViewProps) {
  return (
    <Map
      initialViewState={INITIAL_VIEW}
      mapStyle={mapStyleUrl(styleId)}
      style={{ width: '100%', height: '100%' }}
      attributionControl={{ compact: true }}
      dragRotate={false}
      pitchWithRotate={false}
    >
      <NavigationControl position="top-right" showCompass={false} />
      <ScaleControl position="bottom-right" unit="imperial" />
    </Map>
  )
}
