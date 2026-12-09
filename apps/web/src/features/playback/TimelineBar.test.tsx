import type { Route } from '@spotter/api-client'
import { act, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useEffect } from 'react'

import { axeViolations } from '../../test/axe'
import { planFixture } from '../../test/fixtures'
import { timelineEnd, timelineRange, timelineTicks, usePlaybackControls } from './context'
import { PlaybackProvider } from './PlaybackProvider'
import { type HeatmapStatus, TimelineBar } from './TimelineBar'

/** Sets the timeline's span from the route, as the app does. */
function RangeOf({ route }: { route: Route }) {
  const { setRange } = usePlaybackControls()
  const { end, arrive } = timelineRange(route)
  useEffect(() => setRange({ end, arrive }), [end, arrive, setRange])
  return null
}

const HOUR = 3600

function renderBar(status: HeatmapStatus = 'off', error?: string, totalHours?: number) {
  const plan = planFixture()
  const first = plan.routes[0] as Route
  const route = totalHours === undefined ? first : { ...first, total_seconds: totalHours * HOUR }
  const onToggle = vi.fn<() => void>()
  const onRetry = vi.fn<() => void>()
  const view = render(
    <PlaybackProvider>
      <RangeOf route={route} />
      <TimelineBar plan={plan} route={route} heatmap={{ status, error, onToggle, onRetry }} />
    </PlaybackProvider>,
  )
  return { onToggle, onRetry, container: view.container }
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

  it('jumps 3 hours with Page Up and Page Down, within the 48 hours', () => {
    renderBar()
    const slider = screen.getByRole('slider', { name: 'Time after departure' })
    fireEvent.keyDown(slider, { key: 'PageUp' })
    fireEvent.keyDown(slider, { key: 'PageUp' })
    expect(slider).toHaveValue('6')
    fireEvent.keyDown(slider, { key: 'PageDown' })
    expect(slider).toHaveValue('3')
    fireEvent.keyDown(slider, { key: 'PageDown' })
    fireEvent.keyDown(slider, { key: 'PageDown' })
    expect(slider).toHaveValue('0')
    fireEvent.change(slider, { target: { value: '47' } })
    fireEvent.keyDown(slider, { key: 'PageUp' })
    expect(slider).toHaveValue('48')
  })

  it('plays and pauses', async () => {
    renderBar()
    await userEvent.click(screen.getByRole('button', { name: 'Play the trip' }))
    await userEvent.click(screen.getByRole('button', { name: 'Pause' }))
    expect(screen.getByRole('button', { name: 'Play the trip' })).toBeInTheDocument()
  })

  it('marks the arrival of a trip shorter than 48 hours on the bar', () => {
    const { container } = renderBar('off', undefined, 25)
    const slider = screen.getByRole('slider', { name: 'Time after departure' })
    expect(slider).toHaveAttribute('max', '48')
    expect(screen.getByText('Arrive')).toBeInTheDocument()
    expect(screen.queryByText('+24h')).toBeNull() // too close: gives way to the Arrive label
    expect(screen.getByText('+36h')).toBeInTheDocument()
    const track = container.querySelector<HTMLElement>('.timeline__track')
    expect(track?.style.getPropertyValue('--arrive')).toBe(`${(25 / 48) * 100}%`)
  })

  it('plays to the arrival and stops; playing again goes on through the forecast', () => {
    vi.useFakeTimers({ toFake: ['requestAnimationFrame', 'cancelAnimationFrame', 'performance'] })
    try {
      renderBar('off', undefined, 29)
      const slider = screen.getByRole('slider', { name: 'Time after departure' })
      fireEvent.click(screen.getByRole('button', { name: 'Play the trip' }))
      act(() => vi.advanceTimersByTime(12_000))
      expect(Number((slider as HTMLInputElement).value)).toBeCloseTo(24, 0)
      act(() => vi.advanceTimersByTime(5_000))
      expect(slider).toHaveValue('29')
      expect(screen.getByText(/Truck A has arrived/)).toBeInTheDocument()

      fireEvent.click(screen.getByRole('button', { name: 'Play the forecast after arrival' }))
      act(() => vi.advanceTimersByTime(10_000))
      expect(slider).toHaveValue('48')
      // At the end, play starts the trip over.
      expect(screen.getByRole('button', { name: 'Play the trip' })).toBeInTheDocument()
    } finally {
      vi.useRealTimers()
    }
  })

  it('runs a trip longer than 48 hours to its arrival, past the heatmap', () => {
    renderBar('ready', undefined, 73.5)
    const slider = screen.getByRole('slider', { name: 'Time after departure' })
    expect(slider).toHaveAttribute('max', '74')
    expect(screen.getByText('+72h')).toBeInTheDocument()

    fireEvent.change(slider, { target: { value: '48' } })
    expect(screen.queryByText(/Heatmap ends/)).toBeNull()
    expect(screen.queryByText(/has arrived/)).toBeNull()

    fireEvent.change(slider, { target: { value: '60' } })
    expect(screen.getByText(/Heatmap ends at \+48h/)).toBeInTheDocument()

    fireEvent.change(slider, { target: { value: '74' } })
    expect(screen.getByText(/Truck A has arrived/)).toBeInTheDocument()
  })

  it('plays a long trip through to its end', () => {
    vi.useFakeTimers({ toFake: ['requestAnimationFrame', 'cancelAnimationFrame', 'performance'] })
    try {
      renderBar('off', undefined, 73.5)
      fireEvent.click(screen.getByRole('button', { name: 'Play the trip' }))
      act(() => vi.advanceTimersByTime(40_000))
      expect(screen.getByRole('slider', { name: 'Time after departure' })).toHaveValue('73.5')
      expect(screen.getByText(/Truck A has arrived/)).toBeInTheDocument()
      expect(screen.queryByText('Arrive')).toBeNull() // the bar ends at the arrival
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

  it.each<HeatmapStatus>(['off', 'loading', 'error', 'unavailable'])(
    'has no accessibility violations with the heatmap %s',
    async (status) => {
      const { container } = renderBar(status, 'Weather service is busy.')
      expect(await axeViolations(container)).toEqual([])
    },
  )
})

describe('timeline length', () => {
  const route = (hours: number) => ({
    ...(planFixture().routes[0] as Route),
    total_seconds: hours * HOUR,
  })

  it("lasts at least the heatmap's 48 hours, else until the truck arrives", () => {
    expect(timelineEnd(undefined)).toBe(48)
    expect(timelineEnd(route(3.8))).toBe(48)
    expect(timelineEnd(route(48))).toBe(48)
    expect(timelineEnd(route(73.5))).toBe(74)
  })

  it('marks when the truck arrives, within the timeline', () => {
    expect(timelineRange(route(29))).toEqual({ end: 48, arrive: 29 })
    expect(timelineRange(route(73.5))).toEqual({ end: 74, arrive: 73.5 })
    expect(timelineRange(undefined)).toEqual({ end: 48, arrive: 48 })
  })

  it('labels every 12 hours on 48, sparser on longer trips', () => {
    expect(timelineTicks(48)).toEqual([0, 12, 24, 36, 48])
    expect(timelineTicks(74)).toEqual([0, 24, 48, 72])
    expect(timelineTicks(150)).toEqual([0, 48, 96, 144])
  })
})
