import type { Route } from '@spotter/api-client'
import { act, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { planFixture } from '../../test/fixtures'
import { PlaybackProvider } from './PlaybackProvider'
import { type HeatmapStatus, TimelineBar } from './TimelineBar'

function renderBar(status: HeatmapStatus = 'off', error?: string) {
  const plan = planFixture()
  const onToggle = vi.fn<() => void>()
  const onRetry = vi.fn<() => void>()
  render(
    <PlaybackProvider>
      <TimelineBar
        plan={plan}
        route={plan.routes[0] as Route}
        heatmap={{ status, error, onToggle, onRetry }}
      />
    </PlaybackProvider>,
  )
  return { onToggle, onRetry }
}

describe('TimelineBar', () => {
  it('moves through the 48 hours in 15 minute steps and says where the truck is', () => {
    renderBar()
    const slider = screen.getByRole('slider', { name: 'Time after departure' })
    expect(slider).toHaveAttribute('max', '48')
    expect(slider).toHaveAttribute('step', '0.25')
    expect(screen.getByText(/Truck A at the start/)).toBeInTheDocument()

    fireEvent.change(slider, { target: { value: '1.5' } })
    expect(screen.getByText(/\+1h 30m/)).toBeInTheDocument()
    expect(slider).toHaveAttribute(
      'aria-valuetext',
      expect.stringMatching(/1 h 30 min after departure/),
    )

    fireEvent.change(slider, { target: { value: '48' } })
    expect(screen.getByText(/Truck A has arrived/)).toBeInTheDocument()
  })

  it('plays and pauses', async () => {
    renderBar()
    await userEvent.click(screen.getByRole('button', { name: 'Play the next 48 hours' }))
    await userEvent.click(screen.getByRole('button', { name: 'Pause' }))
    expect(screen.getByRole('button', { name: 'Play the next 48 hours' })).toBeInTheDocument()
  })

  it('plays to the end of the 48 hours in about 24 seconds, then stops', () => {
    vi.useFakeTimers({ toFake: ['requestAnimationFrame', 'cancelAnimationFrame', 'performance'] })
    try {
      renderBar()
      fireEvent.click(screen.getByRole('button', { name: 'Play the next 48 hours' }))
      act(() => vi.advanceTimersByTime(12_000))
      const slider = screen.getByRole('slider', { name: 'Time after departure' })
      expect(Number((slider as HTMLInputElement).value)).toBeCloseTo(24, 0)
      act(() => vi.advanceTimersByTime(13_000))
      expect(slider).toHaveValue('48')
      expect(screen.getByRole('button', { name: 'Play the next 48 hours' })).toBeInTheDocument()
    } finally {
      vi.useRealTimers()
    }
  })

  it('switches the heatmap on and shows that it is loading', async () => {
    const { onToggle } = renderBar('loading')
    const toggle = screen.getByRole('button', { name: /Loading heatmap/ })
    expect(toggle).toHaveAttribute('aria-pressed', 'true')
    expect(toggle).toHaveAttribute('aria-busy', 'true')
    await userEvent.click(toggle)
    expect(onToggle).toHaveBeenCalledOnce()
  })

  it('offers a retry when the heatmap fails', async () => {
    const { onRetry } = renderBar('error', 'Weather service is busy.')
    expect(screen.getByRole('alert')).toHaveTextContent('Weather service is busy.')
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(onRetry).toHaveBeenCalledOnce()
  })

  it('disables the heatmap when the plan has no grid', () => {
    renderBar('unavailable')
    expect(screen.getByRole('button', { name: /Weather heatmap/ })).toBeDisabled()
  })
})
