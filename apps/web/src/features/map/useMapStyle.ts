import { keepPreviousData, useQuery } from '@tanstack/react-query'
import type { StyleSpecification } from 'maplibre-gl'

import { labelLanguages, localizeStyle } from '../../lib/mapLabels'
import { type MapStyleId, mapStyleUrl } from '../../lib/mapStyles'

export interface LoadedStyle {
  id: MapStyleId
  style: StyleSpecification
}

/**
 * A base map style with its labels in the user's language (`lib/mapLabels`). Fetched once per
 * style and kept; while another loads, the current one stays on the map.
 */
export function useMapStyle(id: MapStyleId) {
  const languages = labelLanguages()
  return useQuery({
    queryKey: ['map-style', id, languages],
    queryFn: async ({ signal }): Promise<LoadedStyle> => {
      const response = await fetch(mapStyleUrl(id), { signal })
      if (!response.ok) throw new Error(`The ${id} map style failed to load (${response.status})`)
      const style = (await response.json()) as StyleSpecification
      return { id, style: localizeStyle(style, languages) }
    },
    staleTime: Infinity,
    gcTime: Infinity,
    retry: 1,
    placeholderData: keepPreviousData,
  })
}
