import { DEFAULT_MAP_STYLE, MAP_STYLES, isBusyStyle, mapStyleUrl } from './mapStyles'

describe('mapStyles', () => {
  it('offers the five OpenFreeMap styles with Positron as default', () => {
    expect(MAP_STYLES.map((s) => s.id)).toEqual(['positron', 'bright', 'liberty', 'dark', 'fiord'])
    expect(DEFAULT_MAP_STYLE).toBe('positron')
  })

  it('builds the OpenFreeMap style URL', () => {
    expect(mapStyleUrl('dark')).toBe('https://tiles.openfreemap.org/styles/dark')
  })

  it('flags styles whose road colors clash with the risk palette', () => {
    expect(isBusyStyle('liberty')).toBe(true)
    expect(isBusyStyle('positron')).toBe(false)
  })
})
