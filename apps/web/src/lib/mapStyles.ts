/**
 * Base map styles from OpenFreeMap (free, no API key). Design doc §12.4 / D-2.
 * Positron is the default: its muted palette keeps the risk colors readable.
 */
export const MAP_STYLES = [
  { id: 'positron', label: 'Positron' },
  { id: 'bright', label: 'Bright' },
  { id: 'liberty', label: 'Liberty' },
  { id: 'dark', label: 'Dark' },
  { id: 'fiord', label: 'Fiord' },
] as const

export type MapStyleId = (typeof MAP_STYLES)[number]['id']

export const DEFAULT_MAP_STYLE: MapStyleId = 'positron'

const STYLE_BASE_URL =
  import.meta.env.VITE_MAP_STYLE_BASE_URL ?? 'https://tiles.openfreemap.org/styles'

export function mapStyleUrl(id: MapStyleId): string {
  return `${STYLE_BASE_URL}/${id}`
}

/** Styles whose roads are drawn in yellow/orange and need casing on overlays. */
export function isBusyStyle(id: MapStyleId): boolean {
  return id === 'bright' || id === 'liberty'
}
