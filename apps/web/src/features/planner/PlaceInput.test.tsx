import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'

import { jsonResponse } from '../../test/fixtures'
import { renderWithQuery } from '../../test/render'
import { PlaceInput, type PlaceValue } from './PlaceInput'

const PLACES = [
  { label: 'Chicago, IL', lat: 41.85, lon: -87.65 },
  { label: 'New Chicago, IN', lat: 41.56, lon: -87.27 },
]

function Harness({ onChange }: { onChange: (v: PlaceValue) => void }) {
  const [value, setValue] = useState<PlaceValue>({ text: '' })
  return (
    <PlaceInput
      label="Origin"
      value={value}
      onChange={(v) => {
        setValue(v)
        onChange(v)
      }}
    />
  )
}

afterEach(() => vi.unstubAllGlobals())

describe('PlaceInput', () => {
  it('suggests places and picks one with the keyboard', async () => {
    const fetchMock = vi.fn<typeof fetch>(async () =>
      jsonResponse({ results: PLACES, limited: false }),
    )
    vi.stubGlobal('fetch', fetchMock)
    const onChange = vi.fn<(v: PlaceValue) => void>()
    renderWithQuery(<Harness onChange={onChange} />)

    const input = screen.getByRole('combobox', { name: 'Origin' })
    await userEvent.type(input, 'Chicago')
    expect(await screen.findByRole('option', { name: 'Chicago, IL' })).toBeInTheDocument()
    expect(input).toHaveAttribute('aria-expanded', 'true')
    // Debounced: one request for the whole word, not one per keystroke.
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(String(fetchMock.mock.calls[0]?.[0])).toContain('q=Chicago')

    await userEvent.keyboard('{ArrowDown}{ArrowDown}')
    expect(screen.getByRole('option', { name: 'New Chicago, IN' })).toHaveAttribute(
      'aria-selected',
      'true',
    )
    await userEvent.keyboard('{Enter}')

    expect(onChange).toHaveBeenLastCalledWith({
      text: 'New Chicago, IN',
      point: { lat: 41.56, lon: -87.27 },
    })
    expect(input).toHaveValue('New Chicago, IN')
    expect(input).toHaveAttribute('aria-expanded', 'false')
  })

  it('does not search for fewer than 3 characters', async () => {
    const fetchMock = vi.fn<typeof fetch>(async () =>
      jsonResponse({ results: PLACES, limited: false }),
    )
    vi.stubGlobal('fetch', fetchMock)
    renderWithQuery(<Harness onChange={() => {}} />)
    await userEvent.type(screen.getByRole('combobox', { name: 'Origin' }), 'Ch')
    await new Promise((r) => setTimeout(r, 400))
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('editing a picked place drops its coordinates', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn<typeof fetch>(async () => jsonResponse({ results: PLACES, limited: false })),
    )
    const onChange = vi.fn<(v: PlaceValue) => void>()
    renderWithQuery(<Harness onChange={onChange} />)
    const input = screen.getByRole('combobox', { name: 'Origin' })
    await userEvent.type(input, 'Chicago')
    await userEvent.click(await screen.findByRole('option', { name: 'Chicago, IL' }))
    await userEvent.type(input, 'x')
    expect(onChange).toHaveBeenLastCalledWith({ text: 'Chicago, ILx' })
  })

  it('says when street search is down instead of "no matches"', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn<typeof fetch>(async () => jsonResponse({ results: [], limited: true })),
    )
    renderWithQuery(<Harness onChange={() => {}} />)
    await userEvent.type(screen.getByRole('combobox', { name: 'Origin' }), 'MG Road')
    expect(
      await screen.findByText(/Street search is down right now; cities and towns/),
    ).toBeVisible()
    expect(screen.queryByText(/No matches/)).not.toBeInTheDocument()
  })

  it('notes that only cities and towns are listed while street search is down', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn<typeof fetch>(async () => jsonResponse({ results: PLACES, limited: true })),
    )
    renderWithQuery(<Harness onChange={() => {}} />)
    await userEvent.type(screen.getByRole('combobox', { name: 'Origin' }), 'Chicago')
    expect(await screen.findByRole('option', { name: 'Chicago, IL' })).toBeInTheDocument()
    expect(
      screen.getByText('Street search is down right now: showing cities and towns only.'),
    ).toBeVisible()
  })
})
