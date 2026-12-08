import { checkpoint } from '../test/fixtures'
import { explainCheckpoint, riskInfo } from './risk'

describe('risk', () => {
  it('maps levels to labels', () => {
    expect([0, 1, 2, 3, 4].map((l) => riskInfo(l).label)).toEqual([
      'Low',
      'Moderate',
      'High',
      'Severe',
      'No Travel',
    ])
  })

  it('explains a threshold level by its dominant condition', () => {
    const c = checkpoint({
      level: 2,
      dominant: 'snow',
      factors: [
        { condition: 'wind', value: 10, level: 0, rule: 'THRESHOLD' },
        { condition: 'rain', value: 0, level: 0, rule: 'THRESHOLD' },
        { condition: 'snow', value: 1.2, level: 2, rule: 'THRESHOLD' },
      ],
    })
    expect(explainCheckpoint(c, 20_000)).toBe('Snow 1.20 in/hr → High')
  })

  it('names the load rule (FR-5)', () => {
    const c = checkpoint({
      level: 4,
      factors: [{ condition: 'wind', value: 47, level: 4, rule: 'LOAD_WIND_45_54_OVER_30000_LB' }],
    })
    expect(explainCheckpoint(c, 35_000)).toBe(
      'Wind 47.0 mph with a 35,000 lb load → No Travel (load rule)',
    )
  })
})
