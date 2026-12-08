import type { Recommendation } from '@spotter/api-client'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { planFixture } from '../../test/fixtures'
import { RecommendationBanner } from './RecommendationBanner'

function recommendation(verdict: Recommendation['verdict']): Recommendation {
  return { ...planFixture().recommendation, verdict }
}

const WATCH = { name: 'Watch the next 48 hours on the map' }

describe('RecommendationBanner', () => {
  it.each<Recommendation['verdict']>(['SEVERE', 'NO_SAFE_ROUTE'])(
    'offers to watch the weather when every route is %s',
    async (verdict) => {
      const onWatchWeather = vi.fn<() => void>()
      render(
        <RecommendationBanner
          recommendation={recommendation(verdict)}
          onWatchWeather={onWatchWeather}
        />,
      )
      await userEvent.click(screen.getByRole('button', WATCH))
      expect(onWatchWeather).toHaveBeenCalledOnce()
    },
  )

  it.each<Recommendation['verdict']>(['CLEAR', 'CAUTION'])(
    'does not suggest waiting when the verdict is %s',
    (verdict) => {
      render(
        <RecommendationBanner recommendation={recommendation(verdict)} onWatchWeather={() => {}} />,
      )
      expect(screen.queryByRole('button', WATCH)).not.toBeInTheDocument()
    },
  )

  it('has no button without a handler', () => {
    render(<RecommendationBanner recommendation={recommendation('SEVERE')} />)
    expect(screen.queryByRole('button', WATCH)).not.toBeInTheDocument()
  })
})
