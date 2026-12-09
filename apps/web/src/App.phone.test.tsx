import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { App } from './App'
import { PHONE_QUERY } from './hooks/useMediaQuery'
import { jsonResponse, planFixture } from './test/fixtures'
import { renderWithQuery } from './test/render'

// MapLibre needs WebGL; the phone flow is about the screens around it.
vi.mock('./features/map/LazyMapView', () => ({
  LazyMapView: () => <div data-testid="map" />,
}))

type Handler = () => Response | Promise<Response>
let planHandler: Handler

function useWidth(phone: boolean) {
  vi.stubGlobal(
    'matchMedia',
    (query: string) =>
      ({
        matches: phone && query === PHONE_QUERY,
        media: query,
        addEventListener: () => {},
        removeEventListener: () => {},
      }) as unknown as MediaQueryList,
  )
}

beforeEach(() => {
  planHandler = () => jsonResponse(planFixture())
  vi.stubGlobal(
    'fetch',
    vi.fn<typeof fetch>(async (input) => {
      const url = String(input)
      if (url.startsWith('/api/v1/geocode/')) return jsonResponse({ results: [], limited: false })
      return planHandler()
    }),
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
  window.history.replaceState(null, '')
})

/** The planner panel (found by element: once hidden it has no role to query by). */
function panel(): HTMLElement {
  const el = document.querySelector<HTMLElement>('aside[aria-label="Trip planner"]')
  if (!el) throw new Error('planner panel missing')
  return el
}

async function fillAndSubmit() {
  await userEvent.type(screen.getByRole('combobox', { name: 'Origin' }), 'Dallas, TX')
  await userEvent.type(screen.getByRole('combobox', { name: 'Destination' }), 'Houston, TX')
  await userEvent.type(screen.getByLabelText(/Load/), '42000')
  await userEvent.click(screen.getByRole('button', { name: 'Plan routes' }))
}

describe('phone layout (design doc §12.2)', () => {
  it('plans on a full-screen form, then opens the map with the results in a sheet', async () => {
    useWidth(true)
    let answer: (r: Response) => void = () => {}
    planHandler = () => new Promise((resolve) => (answer = resolve))
    renderWithQuery(<App />)
    expect(panel()).toBeVisible()
    expect(screen.queryByRole('region', { name: 'Routes and checkpoints' })).toBeNull()

    await fillAndSubmit()
    // Still on the form while planning: the button says so.
    expect(screen.getByRole('button', { name: 'Planning routes…' })).toBeInTheDocument()
    expect(panel()).toBeVisible()

    answer(jsonResponse(planFixture()))
    const sheet = await screen.findByRole('region', { name: 'Routes and checkpoints' })
    expect(panel()).not.toBeVisible()
    expect(window.history.state).toEqual({ screen: 'map' })
    expect(
      within(sheet).getByRole('heading', { name: 'Take Route A: clear conditions' }),
    ).toBeInTheDocument()
    expect(within(sheet).getAllByRole('radio', { name: /^Route [ABC]/ })).toHaveLength(3)
    expect(screen.getByText('Dallas, TX → Houston, TX')).toBeInTheDocument()
    // The results live only in the sheet on a phone, not also in the hidden panel.
    expect(within(panel()).queryByRole('radio', { name: /^Route A/, hidden: true })).toBeNull()

    await userEvent.click(within(sheet).getByRole('button', { name: 'Show more details' }))
    expect(sheet).toHaveAttribute('data-snap', 'half')

    // Edit goes back to the form with everything still filled in.
    await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
    await waitFor(() => expect(panel()).toBeVisible())
    expect(screen.getByLabelText(/Load/)).toHaveValue(42_000)
    expect(screen.queryByRole('region', { name: 'Routes and checkpoints' })).toBeNull()
  })

  it('stays on the form when the plan fails, with the reason in view', async () => {
    useWidth(true)
    planHandler = () =>
      jsonResponse({ error: { code: 'NO_ROUTE', message: 'No road connects these places.' } }, 422)
    renderWithQuery(<App />)
    await fillAndSubmit()
    expect(await screen.findByRole('alert')).toHaveTextContent('No road connects these places.')
    expect(panel()).toBeVisible()
    expect(window.history.state).toBeNull()
    expect(screen.queryByRole('region', { name: 'Routes and checkpoints' })).toBeNull()
  })

  it('keeps the desktop layout on wide screens: results in the panel, no sheet', async () => {
    useWidth(false)
    renderWithQuery(<App />)
    await fillAndSubmit()
    expect(
      await within(panel()).findByRole('heading', { name: 'Take Route A: clear conditions' }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Routes and checkpoints' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Edit' })).toBeNull()
  })
})
