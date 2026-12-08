import { createContext, useContext } from 'react'

/** The slider runs from departure to 48 hours later (FR-8). */
export const MAX_HOURS = 48
/** Slider steps: 15 minutes. */
export const STEP_HOURS = 0.25
/** PageUp / PageDown on the slider. */
export const PAGE_HOURS = 3
/** Playback speed: the full 48 hours in 24 seconds. */
export const PLAY_HOURS_PER_SECOND = 2

export interface PlaybackTime {
  /** Hours after departure, fractional while playing. */
  hours: number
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
