import { planFixture } from '../../test/fixtures'
import { timelineRows } from './timeline'

it('interleaves rest stops with checkpoints by mile', () => {
  const route = planFixture().routes.find((r) => r.id === 'B')
  if (!route) throw new Error('fixture has route B')
  expect(timelineRows(route).map((r) => `${r.kind}@${r.mile}`)).toEqual([
    'checkpoint@0',
    'checkpoint@25',
    'stop@30',
    'checkpoint@50',
  ])
})
