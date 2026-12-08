import { useCallback, useSyncExternalStore } from 'react'

/** Phones and small tablets get the two-screen layout (design doc §12.2); same width as the CSS. */
export const PHONE_QUERY = '(max-width: 800px)'

/** Whether a media query matches, kept current as the window changes. False without matchMedia. */
export function useMediaQuery(query: string): boolean {
  const subscribe = useCallback(
    (onChange: () => void) => {
      const list = window.matchMedia?.(query)
      list?.addEventListener('change', onChange)
      return () => list?.removeEventListener('change', onChange)
    },
    [query],
  )
  return useSyncExternalStore(
    subscribe,
    () => window.matchMedia?.(query).matches ?? false,
    () => false,
  )
}

export function useIsPhone(): boolean {
  return useMediaQuery(PHONE_QUERY)
}
