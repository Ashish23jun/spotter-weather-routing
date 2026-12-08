import { planFixture } from '../../test/fixtures'
import { heatmapRequest } from './queries'

describe('heatmapRequest', () => {
  it("sends the plan's grid back with its departure and load", () => {
    const plan = planFixture()
    expect(heatmapRequest(plan)).toEqual({
      step_deg: 0.25,
      nodes: [[-100, 40]],
      departure: plan.departure,
      load_lb: 42_000,
    })
  })

  it('is null without a plan or without a grid', () => {
    expect(heatmapRequest(undefined)).toBeNull()
    expect(heatmapRequest({ ...planFixture(), heatmap_grid: null })).toBeNull()
  })
})
