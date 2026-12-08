import {
  Color,
  createExpression,
  latest,
  type StylePropertySpecification,
} from '@maplibre/maplibre-gl-style-spec'

import { RISK_LEVELS } from '../../lib/risk'
import { RISK_COLOR } from './layerStyle'

// RISK_COLOR is built with a spread that TypeScript cannot check, so compile it with MapLibre's
// own style-spec against the two paint properties that use it, and evaluate it per level.
type Use = readonly [name: string, spec: StylePropertySpecification]

// `latest` is typed as plain JSON (strings widened); its entries are property specifications.
const spec = (json: unknown) => json as StylePropertySpecification

const USES: readonly Use[] = [
  ['line-color', spec(latest.paint_line['line-color'])],
  ['circle-color', spec(latest.paint_circle['circle-color'])],
]

function compile(property: Use) {
  const compiled = createExpression(RISK_COLOR, property[0], property[1])
  if (compiled.result !== 'success')
    throw new Error(compiled.value.map((e) => e.message).join('; '))
  return compiled.value
}

function colourFor(level: number): Color {
  return compile(USES[0] as Use).evaluate(
    { zoom: 6 },
    { type: 'Point', properties: { level } },
  ) as Color
}

describe('RISK_COLOR', () => {
  it.each(USES)('is a valid expression for %s', (...property) => {
    expect(() => compile(property)).not.toThrow()
  })

  it.each(RISK_LEVELS.map((r) => [r.level, r.hex] as const))(
    'colours level %i as %s',
    (level, hex) => {
      expect(colourFor(level)).toEqual(Color.parse(hex))
    },
  )

  it('falls back to Low for an unexpected level', () => {
    expect(colourFor(9)).toEqual(Color.parse(RISK_LEVELS[0]?.hex))
  })
})
