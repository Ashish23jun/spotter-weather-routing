import { type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from 'react'

import {
  HEATMAP_SPAN_HOURS,
  PLAY_HOURS_PER_SECOND,
  type PlaybackControls,
  PlaybackControlsContext,
  type PlaybackTime,
  PlaybackTimeContext,
  type TimelineRange,
} from './context'

/** A frame gap longer than this (a background tab) doesn't jump the clock ahead. */
const MAX_FRAME_SECONDS = 0.1

const FULL: TimelineRange = { end: HEATMAP_SPAN_HOURS, arrive: HEATMAP_SPAN_HOURS }

export function PlaybackProvider({ children }: { children: ReactNode }) {
  const [hours, setHoursState] = useState(0)
  const [range, setRangeState] = useState<TimelineRange>(FULL)
  const [playing, setPlaying] = useState(false)
  // The animation loop reads the latest time and span without restarting on every frame.
  const hoursRef = useRef(0)
  const rangeRef = useRef<TimelineRange>(FULL)
  // Where the current playback stops: the arrival, or the end.
  const stopRef = useRef(HEATMAP_SPAN_HOURS)

  const setHours = useCallback((next: number) => {
    hoursRef.current = Math.min(rangeRef.current.end, Math.max(0, next))
    setHoursState(hoursRef.current)
  }, [])

  useEffect(() => {
    if (!playing) return
    let last = performance.now()
    let frame = requestAnimationFrame(function tick(now) {
      const dt = Math.min((now - last) / 1000, MAX_FRAME_SECONDS)
      last = now
      setHours(Math.min(stopRef.current, hoursRef.current + dt * PLAY_HOURS_PER_SECOND))
      if (hoursRef.current >= stopRef.current) setPlaying(false)
      else frame = requestAnimationFrame(tick)
    })
    return () => cancelAnimationFrame(frame)
  }, [playing, setHours])

  const controls = useMemo<PlaybackControls>(
    () => ({
      seek: (next) => {
        setPlaying(false)
        setHours(next)
      },
      play: ({ throughEnd = false } = {}) => {
        const { end, arrive } = rangeRef.current
        // Nothing left to play (or under an hour of forecast after arriving): start over.
        if (hoursRef.current >= end || (hoursRef.current >= arrive && end - arrive < 1)) setHours(0)
        stopRef.current = throughEnd || hoursRef.current >= arrive ? end : arrive
        setPlaying(true)
      },
      pause: () => setPlaying(false),
      reset: () => {
        setPlaying(false)
        setHours(0)
      },
      setRange: (next) => {
        rangeRef.current = next
        stopRef.current = Math.min(stopRef.current, next.end)
        setRangeState(next)
        if (hoursRef.current > next.end) setHours(next.end)
      },
    }),
    [setHours],
  )
  const time = useMemo<PlaybackTime>(() => ({ hours, ...range, playing }), [hours, range, playing])
  return (
    <PlaybackControlsContext.Provider value={controls}>
      <PlaybackTimeContext.Provider value={time}>{children}</PlaybackTimeContext.Provider>
    </PlaybackControlsContext.Provider>
  )
}
