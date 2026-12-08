import type { ExpressionSpecification } from 'maplibre-gl'

import { RISK_LEVELS } from '../../lib/risk'

/** Layer ids the map listens to for hover and click (topmost first wins). */
export const INTERACTIVE_LAYERS = ['checkpoints', 'route-hit']

/** Grey for routes that are not selected: never confused with a risk colour. */
export const INACTIVE_COLOR = '#64748b'

/** `level` property → risk colour (design doc §12.6). */
export const RISK_COLOR = [
  'match',
  ['get', 'level'],
  ...RISK_LEVELS.flatMap((r) => [r.level, r.hex]),
  RISK_LEVELS[0]?.hex ?? '#16a34a',
  // TypeScript can't type a spread `match`; the shape is checked by the test.
] as unknown as ExpressionSpecification
