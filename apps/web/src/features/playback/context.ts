import type { Route } from '@spotter/api-client'
import { createContext, useContext } from 'react'

/**
 * The heatmap's forecast hours after departure (FR-8), and so the shortest the timeline gets.
 * Longer trips run the slider on to the selected truck's arrival.
 */
export const HEATMAP_SPAN_HOURS = 48
/** Slider steps: 15 minutes. */
export const STEP_HOURS = 0.25
/** PageUp / PageDown on the slider. */
export const PAGE_HOURS = 3
/** Playback speed: 48 hours in 24 seconds. */
export const PLAY_HOURS_PER_SECOND = 2

/** Where the timeline ends for a route: its arrival, rounded up to the hour, and at least 48 h. */
export function timelineEnd(route: Route | undefined): number {
  if (!route) return HEATMAP_SPAN_HOURS
  return Math.max(HEATMAP_SPAN_HOURS, Math.ceil(route.total_seconds / 3600))
}

/** Hour labels under the slider: every 12 h on a 48 h timeline, sparser on longer ones. */
export function timelineTicks(end: number): number[] {
  const step = 12 * Math.ceil(end / HEATMAP_SPAN_HOURS)
  const ticks = []
  for (let t = 0; t <= end; t += step) ticks.push(t)
  return ticks
}

export interface PlaybackTime {
  /** Hours after departure, fractional while playing. */
  hours: number
  /** The slider's last hour (see `timelineEnd`). */
  end: number
  playing: boolean
}

/** Stable for the app's lifetime, so reading only these never re-renders on a frame. */
export interface PlaybackControls {
  /** Jump to a time (pauses playback). */
  seek: (hours: number) => void
  play: () => void
  pause: () => void
  /** Back to departure, paused: for a new plan. */
  reset: () => void
  /** Sets the last hour; a time past it moves back to it. */
  setEnd: (hours: number) => void
}

export const PlaybackTimeContext = createContext<PlaybackTime | null>(null)
export const PlaybackControlsContext = createContext<PlaybackControls | null>(null)

function required<T>(value: T | null): T {
  if (!value) throw new Error('playback hooks must be used inside <PlaybackProvider>')
  return value
}

/**
 * Slider time and controls. Only the slider, the heatmap layers and the truck read the time,
 * so playback re-renders those three and nothing else.
 */
export function usePlayback(): PlaybackTime & PlaybackControls {
  return { ...required(useContext(PlaybackTimeContext)), ...usePlaybackControls() }
}

export function usePlaybackControls(): PlaybackControls {
  return required(useContext(PlaybackControlsContext))
}
