import type { FeatureCollection, Point } from 'geojson'
import { useEffect, useMemo, useState } from 'react'
import { Layer, Source } from 'react-map-gl/maplibre'

import { prefersReducedMotion } from '../../lib/motion'
import { HEATMAP_SPAN_HOURS, usePlayback } from '../playback/context'
import {
  HEATMAP_ALPHA,
  HEATMAP_COLOR,
  HEATMAP_HOURS,
  type HeatmapField,
  heatmapIntensity,
  hourOpacities,
  hourProperty,
  opacityExpression,
  radiusExpression,
} from './heatmap'

const EMPTY: FeatureCollection<Point> = { type: 'FeatureCollection', features: [] }
const HOURS = Array.from({ length: HEATMAP_HOURS }, (_, hour) => hour)
const FADE_IN_MS = 500

interface HeatmapLayersProps {
  /** Null until the heatmap has loaded. */
  field: HeatmapField | null
  visible: boolean
}

/**
 * Always mounted with the plan, before the route layers, so the heatmap stays underneath them
 * (also when a style switch re-adds every layer in order). Until it loads the source is empty
 * and every layer is at opacity 0, which MapLibre skips.
 */
export function HeatmapLayers({ field, visible }: HeatmapLayersProps) {
  const { hours } = usePlayback()
  const fade = useFadeIn(visible ? field : null)

  const base = useMemo(
    () =>
      field && {
        'heatmap-radius': radiusExpression(field.stepDeg),
        'heatmap-intensity': heatmapIntensity(field.midLat),
        'heatmap-color': HEATMAP_COLOR,
        // Opacity follows the slider frame by frame: no easing between values.
        'heatmap-opacity-transition': { duration: 0, delay: 0 },
      },
    [field],
  )
  // Past its 48 hours the heatmap hides rather than holding its last hour as if current.
  const opacities =
    field && visible && hours <= HEATMAP_SPAN_HOURS
      ? hourOpacities(hours + field.offsetHours, field.hours, HEATMAP_ALPHA * fade)
      : null

  return (
    <Source id="heatmap" type="geojson" data={field?.collection ?? EMPTY}>
      {HOURS.map((hour) => (
        <Layer
          key={hour}
          id={`heatmap-${hour}`}
          type="heatmap"
          paint={{
            'heatmap-weight': ['get', hourProperty(hour)],
            ...base,
            'heatmap-opacity':
              field && opacities ? opacityExpression(field.stepDeg, opacities[hour] ?? 0) : 0,
          }}
        />
      ))}
    </Source>
  )
}

/** 0 → 1 over a short time when a heatmap appears (at once under reduced motion). */
function useFadeIn(target: unknown): number {
  const initial = () => ({ target, progress: target && !prefersReducedMotion() ? 0 : 1 })
  const [state, setState] = useState(initial)
  // A new target starts from 0 in this same render, so it never flashes at full opacity.
  if (state.target !== target) setState(initial())

  useEffect(() => {
    if (!target || prefersReducedMotion()) return
    const start = performance.now()
    let frame = requestAnimationFrame(function tick(now) {
      const progress = Math.min(1, (now - start) / FADE_IN_MS)
      setState({ target, progress })
      if (progress < 1) frame = requestAnimationFrame(tick)
    })
    return () => cancelAnimationFrame(frame)
  }, [target])
  return state.progress
}
