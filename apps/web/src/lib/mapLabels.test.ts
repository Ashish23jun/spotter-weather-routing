import type { StyleSpecification } from 'maplibre-gl'

import { labelExpression, labelLanguages, localizeStyle } from './mapLabels'

/** OpenFreeMap's label: the Latin name, then the local one when it differs. */
const BOTH_SCRIPTS = [
  'case',
  ['has', 'name:nonlatin'],
  ['concat', ['get', 'name:latin'], '\n', ['get', 'name:nonlatin']],
  ['coalesce', ['get', 'name_en'], ['get', 'name']],
]

describe('labelLanguages', () => {
  it.each([
    [['en-IN'], ['en']],
    [
      ['en-US', 'hi'],
      ['en', 'hi'],
    ],
    [['hi-IN'], ['hi', 'en']],
    [
      ['fr-FR', 'en'],
      ['fr', 'en'],
    ],
    [['zh-TW'], ['zh-Hant', 'zh', 'en']],
    [['zh-CN'], ['zh-Hans', 'zh', 'en']],
    [['nb-NO'], ['no', 'en']],
    [['not a tag'], ['en']],
    [[], ['en']],
  ])('reads %j as %j', (locales, expected) => {
    expect(labelLanguages(locales)).toEqual(expected)
  })
})

describe('localizeStyle', () => {
  const style: StyleSpecification = {
    version: 8,
    sources: {},
    layers: [
      { id: 'water', type: 'fill', source: 's', 'source-layer': 'water' },
      {
        id: 'city',
        type: 'symbol',
        source: 's',
        'source-layer': 'place',
        layout: { 'text-field': BOTH_SCRIPTS as never, 'text-size': 14 },
      },
      {
        id: 'road-name',
        type: 'symbol',
        source: 's',
        'source-layer': 'transportation_name',
        layout: { 'text-field': '{name:latin} {name:nonlatin}' },
      },
      {
        id: 'shield',
        type: 'symbol',
        source: 's',
        'source-layer': 'transportation_name',
        layout: { 'text-field': ['to-string', ['get', 'ref']] },
      },
    ],
  }

  it('shows every name in one language, keeping road numbers and the rest of the style', () => {
    const out = localizeStyle(style, ['en'])
    const layout = (id: string) =>
      out.layers.find((l) => l.id === id)?.layout as Record<string, unknown> | undefined
    const english = labelExpression(['en'])
    expect(layout('city')).toEqual({ 'text-field': english, 'text-size': 14 })
    expect(layout('road-name')).toEqual({ 'text-field': english })
    expect(layout('shield')).toEqual({ 'text-field': ['to-string', ['get', 'ref']] })
    expect(out.layers[0]).toBe(style.layers[0])
    expect(style.layers[1]).toMatchObject({ layout: { 'text-field': BOTH_SCRIPTS } })
  })

  it('falls back from the user language to English, a transliteration, then the local name', () => {
    expect(labelExpression(['hi', 'en'])).toEqual([
      'coalesce',
      ['get', 'name:hi'],
      ['get', 'name:en'],
      ['get', 'name_en'],
      ['get', 'name:latin'],
      ['get', 'name'],
    ])
  })
})
