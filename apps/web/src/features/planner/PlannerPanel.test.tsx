import type { PlanRequest } from '@spotter/api-client'
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'

import { axeViolations } from '../../test/axe'
import { jsonResponse, planFixture } from '../../test/fixtures'
import { renderWithQuery } from '../../test/render'
import { SelectionProvider } from '../selection/SelectionProvider'
import { PlannerPanel } from './PlannerPanel'

function Harness() {
  const [request, setRequest] = useState<PlanRequest | null>(null)
  return (
    <SelectionProvider>
      <PlannerPanel request={request} onRequest={setRequest} />
    </SelectionProvider>
  )
}

type Handler = (url: string, init?: RequestInit) => Response
let planHandler: Handler

beforeEach(() => {
  planHandler = () => jsonResponse(planFixture())
  vi.stubGlobal(
    'fetch',
    vi.fn<typeof fetch>(async (input, init) => {
      const url = String(input)
      if (url.startsWith('/api/v1/geocode/')) return jsonResponse({ results: [] })
      return planHandler(url, init)
    }),
  )
})

afterEach(() => vi.unstubAllGlobals())

async function fillAndSubmit() {
  await userEvent.type(screen.getByRole('combobox', { name: 'Origin' }), 'Dallas, TX')
  await userEvent.type(screen.getByRole('combobox', { name: 'Destination' }), 'Houston, TX')
  await userEvent.type(screen.getByLabelText(/Load/), '42000')
  await userEvent.click(screen.getByRole('button', { name: 'Plan routes' }))
}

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
    expect(screen.getByText('Load plus truck exceeds 80,000 lb.')).toBeInTheDocument()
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
})
