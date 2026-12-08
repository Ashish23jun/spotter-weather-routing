import { type ComponentProps, lazy, Suspense, useState } from 'react'

import { ErrorBoundary, type FallbackProps } from '../../components/ErrorBoundary'
import type { MapView as MapViewComponent } from './MapView'

type MapViewProps = ComponentProps<typeof MapViewComponent>

/** A fresh loader each time: React.lazy remembers a failed import and would only rethrow it. */
function loadMapView() {
  return lazy(() => import('./MapView').then((m) => ({ default: m.MapView })))
}

function MapLoadFailed({ reset }: FallbackProps) {
  return (
    <div className="map-fallback" role="alert">
      <p>
        <strong>The map couldn't load.</strong> The recommendation, routes and checkpoints are all
        in the planner.
      </p>
      <button type="button" className="button" onClick={reset}>
        Try again
      </button>
    </div>
  )
}

/**
 * The map, loaded on its own. MapLibre is most of the JavaScript (design doc §7.1), so the
 * planner renders and works at once while it arrives. If the map's code fails to load or
 * the map throws, the planner keeps working and the map offers to try again.
 */
export function LazyMapView(props: MapViewProps) {
  const [MapView, setMapView] = useState(loadMapView)
  return (
    <ErrorBoundary
      FallbackComponent={MapLoadFailed}
      onReset={() => setMapView(() => loadMapView())}
    >
      <Suspense fallback={<div className="map-fallback">Loading the map…</div>}>
        <MapView {...props} />
      </Suspense>
    </ErrorBoundary>
  )
}
