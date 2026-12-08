import { type ReactNode, useMemo, useState } from 'react'

import { type Focus, type Selection, SelectionContext } from './context'

/** UI state shared by the planner panel and the map (design doc §12.2). */
export function SelectionProvider({ children }: { children: ReactNode }) {
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [focus, setFocus] = useState<Focus | null>(null)
  const value = useMemo<Selection>(
    () => ({
      selectedId,
      select: (routeId) => {
        setSelectedId(routeId)
        // A focused checkpoint belongs to one route; keep it only if that route stays selected.
        setFocus((f) => (f && f.route === routeId ? f : null))
      },
      focus,
      setFocus,
    }),
    [selectedId, focus],
  )
  return <SelectionContext.Provider value={value}>{children}</SelectionContext.Provider>
}
