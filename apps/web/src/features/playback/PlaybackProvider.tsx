import { type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from 'react'

import {
  HEATMAP_SPAN_HOURS,
  PLAY_HOURS_PER_SECOND,
  type PlaybackControls,
  PlaybackControlsContext,
  type PlaybackTime,
  PlaybackTimeContext,
} from './context'

/** A frame gap longer than this (a background tab) doesn't jump the clock ahead. */
const MAX_FRAME_SECONDS = 0.1

export function PlaybackProvider({ children }: { children: ReactNode }) {
  const [hours, setHoursState] = useState(0)
  const [end, setEndState] = useState(HEATMAP_SPAN_HOURS)
  const [playing, setPlaying] = useState(false)
  // The animation loop reads the latest time and end without restarting on every frame.
  const hoursRef = useRef(0)
  const endRef = useRef(HEATMAP_SPAN_HOURS)

  const setHours = useCallback((next: number) => {
    hoursRef.current = Math.min(endRef.current, Math.max(0, next))
    setHoursState(hoursRef.current)
  }, [])

  useEffect(() => {
    if (!playing) return
    let last = performance.now()
    let frame = requestAnimationFrame(function tick(now) {
      const dt = Math.min((now - last) / 1000, MAX_FRAME_SECONDS)
      last = now
      setHours(hoursRef.current + dt * PLAY_HOURS_PER_SECOND)
      if (hoursRef.current >= endRef.current) setPlaying(false)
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
      play: () => {
        if (hoursRef.current >= endRef.current) setHours(0) // play again from the start
        setPlaying(true)
      },
      pause: () => setPlaying(false),
      reset: () => {
        setPlaying(false)
        setHours(0)
      },
      setEnd: (next) => {
        endRef.current = next
        setEndState(next)
        if (hoursRef.current > next) setHours(next)
      },
    }),
    [setHours],
  )
  const time = useMemo<PlaybackTime>(() => ({ hours, end, playing }), [hours, end, playing])
  return (
    <PlaybackControlsContext.Provider value={controls}>
      <PlaybackTimeContext.Provider value={time}>{children}</PlaybackTimeContext.Provider>
    </PlaybackControlsContext.Provider>
  )
}
