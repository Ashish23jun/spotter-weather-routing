import { createContext, useContext } from 'react'

/** A checkpoint the user clicked on the map or in the table; its popup is open. */
export interface Focus {
  route: string
  seq: number
}

export interface Selection {
  /** The user's route pick, or null to show the plan's recommended route. */
  selectedId: string | null
  select: (routeId: string | null) => void
  focus: Focus | null
  setFocus: (focus: Focus | null) => void
}

export const SelectionContext = createContext<Selection | null>(null)

export function useSelection(): Selection {
  const selection = useContext(SelectionContext)
  if (!selection) throw new Error('useSelection must be used inside <SelectionProvider>')
  return selection
}
