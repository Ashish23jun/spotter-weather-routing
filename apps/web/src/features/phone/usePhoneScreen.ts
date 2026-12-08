import { useCallback, useEffect, useState } from 'react'

/** On phones the trip form and the map each take the whole screen (design doc §12.2). */
export type PhoneScreen = 'form' | 'map'

const MAP_STATE = { screen: 'map' } as const

function isMapEntry(state: unknown): boolean {
  return (state as { screen?: unknown } | null)?.screen === 'map'
}

/**
 * Which phone screen is showing. Opening the map adds a browser history entry, so the phone's
 * own back button (or swipe) returns to the form instead of leaving the app.
 */
export function usePhoneScreen() {
  // Always the form after a reload: there is no plan to show on the map yet.
  const [screen, setScreen] = useState<PhoneScreen>('form')

  useEffect(() => {
    const onPop = (event: PopStateEvent) => setScreen(isMapEntry(event.state) ? 'map' : 'form')
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])

  const showMap = useCallback(() => {
    if (!isMapEntry(window.history.state)) window.history.pushState(MAP_STATE, '')
    setScreen('map')
  }, [])

  const showForm = useCallback(() => {
    // Going back through history keeps the back button and the Edit button in step.
    if (isMapEntry(window.history.state)) window.history.back()
    else setScreen('form')
  }, [])

  return { screen, showMap, showForm }
}
