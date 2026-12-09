import type { PlanRequest } from '@spotter/api-client'
import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'

import { setUnitSystem } from '../../lib/units'
import { axeViolations } from '../../test/axe'
import { jsonResponse, planFixture } from '../../test/fixtures'
import { renderWithQuery } from '../../test/render'
import { SelectionProvider } from '../selection/SelectionProvider'
import { useTripDraft } from '../trip/context'
import { TripDraftProvider } from '../trip/TripDraftProvider'
import { PlannerPanel } from './PlannerPanel'

function Harness() {
  const [request, setRequest] = useState<PlanRequest | null>(null)
  return (
    <TripDraftProvider>
      <SelectionProvider>
        <PlannerPanel request={request} onRequest={setRequest} />
        <PickingProbe />
      </SelectionProvider>
    </TripDraftProvider>
  )
}

/** Stands in for the map: shows which field a tap would set. */
function PickingProbe() {
  const { picking } = useTripDraft()
  return <p data-testid="picking">{picking ?? 'none'}</p>
}

type Handler = (url: string, init?: RequestInit) => Response
let planHandler: Handler

beforeEach(() => {
  planHandler = () => jsonResponse(planFixture())
  vi.stubGlobal(
    'fetch',
    vi.fn<typeof fetch>(async (input, init) => {
      const url = String(input)
      if (url.startsWith('/api/v1/geocode/')) return jsonResponse({ results: [], limited: false })
      if (url.startsWith('/api/v1/reverse-geocode/'))
        return jsonResponse({
          label: 'Connaught Place, New Delhi, India',
          lat: 28.6315,
          lon: 77.2167,
        })
      return planHandler(url, init)
    }),
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

function stubLocation(result: GeolocationPosition | GeolocationPositionError) {
  const getCurrentPosition = vi.fn<Geolocation['getCurrentPosition']>((ok, fail) => {
    if ('coords' in result) ok(result)
    else fail?.(result)
  })
  Object.defineProperty(navigator, 'geolocation', {
    value: { getCurrentPosition },
    configurable: true,
  })
  return getCurrentPosition
}

async function fillAndSubmitLoad(load: string) {
  await userEvent.type(screen.getByRole('combobox', { name: 'Origin' }), 'Dallas, TX')
  await userEvent.type(screen.getByRole('combobox', { name: 'Destination' }), 'Houston, TX')
  await userEvent.type(screen.getByLabelText(/Load/), load)
  await userEvent.click(screen.getByRole('button', { name: 'Plan routes' }))
}

const fillAndSubmit = () => fillAndSubmitLoad('42000')

describe('PlannerPanel', () => {
  it('shows field errors before sending anything', async () => {
    renderWithQuery(<Harness />)
    await userEvent.click(screen.getByRole('button', { name: 'Plan routes' }))
    expect(screen.getByText('Enter the origin.')).toBeInTheDocument()
    expect(screen.getByText('Enter the load weight.')).toBeInTheDocument()
    expect(fetch).not.toHaveBeenCalled()
    // Focus goes to the first invalid field, on the very first try.
    await waitFor(() => expect(screen.getByRole('combobox', { name: 'Origin' })).toHaveFocus())
  })

  it('plans a trip: recommendation, ranked cards and the recommended route first', async () => {
    let sent: unknown
    planHandler = (_url, init) => {
      sent = JSON.parse(String(init?.body))
      return jsonResponse(planFixture())
    }
    renderWithQuery(<Harness />)
    await fillAndSubmit()

    expect(
      await screen.findByRole('heading', { name: 'Take Route A: clear conditions' }),
    ).toBeInTheDocument()
    expect(screen.getByText('0 Severe miles vs 25.0 on Route B')).toBeInTheDocument()
    expect(
      screen.getByText(/Load plus truck \(85,000 lb\) is over the US federal limit of 80,000 lb/),
    ).toBeInTheDocument()
    expect(sent).toMatchObject({
      origin: { text: 'Dallas, TX' },
      load_lb: 42_000,
      interval_mi: 25,
      apply_hos: true,
    })

    const cards = screen.getAllByRole('radio', { name: /^Route [ABC]/ })
    expect(cards.map((c) => c.getAttribute('aria-label'))).toEqual([
      'Route A, recommended, via I 10',
      'Route C, via I 20',
      'Route B, via I 30',
    ])
    expect(cards[0]).toBeChecked()
    expect(screen.getByText('Route A: 3 checkpoints')).toBeInTheDocument()
  })

  it('switches the checkpoint table to the selected route and explains its risk', async () => {
    renderWithQuery(<Harness />)
    await fillAndSubmit()
    await userEvent.click(await screen.findByRole('radio', { name: /^Route B/ }))

    const table = screen.getByRole('table', { name: 'Route B: 3 checkpoints, 1 rest stop' })
    expect(
      within(table).getByText('Wind 38.0 mph with a 42,000 lb load → Severe (load rule)'),
    ).toBeInTheDocument()
    expect(within(table).getByText(/^Break, 30 min, until/)).toBeInTheDocument()
  })

  it('marks the checkpoint picked for the map, and drops it when another route is selected', async () => {
    renderWithQuery(<Harness />)
    await fillAndSubmit()
    const show = await screen.findByRole('button', { name: 'Show mile 25 on the map' })
    await userEvent.click(show)
    expect(show.closest('tr')).toHaveAttribute('aria-current', 'true')

    await userEvent.click(screen.getByRole('radio', { name: /^Route C/ }))
    const again = screen.getByRole('button', { name: 'Show mile 25 on the map' })
    expect(again.closest('tr')).not.toHaveAttribute('aria-current')
  })

  it('has no accessibility violations, with field errors or with a plan', async () => {
    const { container } = renderWithQuery(<Harness />)
    await userEvent.click(screen.getByRole('button', { name: 'Plan routes' }))
    expect(await axeViolations(container)).toEqual([])

    await fillAndSubmit()
    await screen.findByRole('radio', { name: /^Route A/ })
    expect(await axeViolations(container)).toEqual([])
  })

  it('puts a server error on the field it is about', async () => {
    planHandler = () =>
      jsonResponse(
        {
          error: {
            code: 'LOCATION_NOT_FOUND',
            message: 'Couldn’t find “Houston, TX”.',
            field: 'destination',
          },
        },
        422,
      )
    renderWithQuery(<Harness />)
    await fillAndSubmit()
    const destination = screen.getByRole('combobox', { name: 'Destination' })
    expect(await screen.findByText('Couldn’t find “Houston, TX”.')).toBeInTheDocument()
    expect(destination).toHaveAttribute('aria-invalid', 'true')

    await userEvent.type(destination, '!')
    expect(screen.queryByText('Couldn’t find “Houston, TX”.')).not.toBeInTheDocument()
  })

  it('offers a retry for transient failures', async () => {
    let calls = 0
    planHandler = () => {
      calls += 1
      return calls === 1
        ? jsonResponse(
            { error: { code: 'UPSTREAM_RATE_LIMITED', message: 'Try again in 60 seconds.' } },
            503,
          )
        : jsonResponse(planFixture())
    }
    renderWithQuery(<Harness />)
    await fillAndSubmit()
    expect(await screen.findByRole('heading', { name: 'Weather service busy' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(
      await screen.findByRole('heading', { name: 'Take Route A: clear conditions' }),
    ).toBeInTheDocument()
  })

  it('does not offer a retry for errors about the trip itself', async () => {
    planHandler = () =>
      jsonResponse({ error: { code: 'NO_ROUTE', message: 'No drivable route.' } }, 422)
    renderWithQuery(<Harness />)
    await fillAndSubmit()
    expect(await screen.findByRole('heading', { name: 'No drivable route' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Try again' })).not.toBeInTheDocument()
  })

  it('fills the origin from the user’s location and names it', async () => {
    const located = stubLocation({
      coords: { latitude: 28.6315, longitude: 77.2167, accuracy: 40 },
    } as GeolocationPosition)
    renderWithQuery(<Harness />)
    await userEvent.click(screen.getByRole('button', { name: 'Use my location as the origin' }))
    expect(located).toHaveBeenCalledOnce()
    const origin = screen.getByRole('combobox', { name: 'Origin' })
    await waitFor(() => expect(origin).toHaveValue('Connaught Place, New Delhi, India'))
    expect(screen.getAllByText('Exact location set')).toHaveLength(1)

    let sent: { origin?: unknown } = {}
    planHandler = (_url, init) => {
      sent = JSON.parse(String(init?.body))
      return jsonResponse(planFixture())
    }
    await userEvent.type(screen.getByRole('combobox', { name: 'Destination' }), 'Agra')
    await userEvent.type(screen.getByLabelText(/Load/), '20000')
    await userEvent.click(screen.getByRole('button', { name: 'Plan routes' }))
    await waitFor(() =>
      expect(sent.origin).toEqual({
        text: 'Connaught Place, New Delhi, India',
        lat: 28.6315,
        lon: 77.2167,
      }),
    )
  })

  it('explains a blocked location and lets the user carry on', async () => {
    stubLocation({ code: 1, message: 'denied' } as GeolocationPositionError)
    renderWithQuery(<Harness />)
    await userEvent.click(screen.getByRole('button', { name: 'Use my location as the origin' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/Location access is blocked/)
    // Typing a place instead clears the message.
    await userEvent.type(screen.getByRole('combobox', { name: 'Origin' }), 'Delhi')
    expect(screen.queryByText(/Location access is blocked/)).not.toBeInTheDocument()
  })

  it('arms the map to pick a place, and toggles off', async () => {
    renderWithQuery(<Harness />)
    const pick = screen.getByRole('button', { name: 'Pick the destination on the map' })
    await userEvent.click(pick)
    expect(pick).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByTestId('picking')).toHaveTextContent('destination')
    await userEvent.click(pick)
    expect(screen.getByTestId('picking')).toHaveTextContent('none')
  })

  it('takes the load in kilograms in metric, sends pounds and shows kilometres', async () => {
    setUnitSystem('metric')
    let sent: { load_lb?: number; interval_mi?: number } = {}
    planHandler = (_url, init) => {
      sent = JSON.parse(String(init?.body))
      return jsonResponse(planFixture())
    }
    renderWithQuery(<Harness />)
    expect(screen.getByLabelText('Load (kg)')).toBeInTheDocument()
    expect(screen.getByRole('radio', { name: '40\u00a0km' })).toBeChecked()
    await fillAndSubmitLoad('20000')
    await screen.findByRole('heading', { name: 'Take Route A: clear conditions' })
    expect(sent.load_lb).toBeCloseTo(44_092.45, 2)
    expect(sent.interval_mi).toBe(25)
    expect(screen.getByRole('columnheader', { name: 'Km' })).toBeInTheDocument()
    expect(
      screen.getByText(/Load plus truck \(38,555 kg\) is over the US federal limit of 36,287 kg/),
    ).toBeInTheDocument()
  })

  it('keeps a typed load in the unit it was typed in when the units change', async () => {
    renderWithQuery(<Harness />)
    await userEvent.type(screen.getByLabelText('Load (lb)'), '42000')
    act(() => setUnitSystem('metric'))
    expect(screen.getByLabelText('Load (lb)')).toHaveValue(42_000)
    expect(screen.getByText(/About 19,051\skg/)).toBeInTheDocument()
    await userEvent.clear(screen.getByLabelText('Load (lb)'))
    expect(screen.getByLabelText('Load (kg)')).toHaveValue(null)
  })
})
