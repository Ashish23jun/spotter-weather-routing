import { act, renderHook, waitFor } from '@testing-library/react'

import { usePhoneScreen } from './usePhoneScreen'

afterEach(() => window.history.replaceState(null, ''))

describe('usePhoneScreen', () => {
  it('opens the map as a history entry, so the back button returns to the form', async () => {
    const { result } = renderHook(() => usePhoneScreen())
    expect(result.current.screen).toBe('form')

    act(() => result.current.showMap())
    expect(result.current.screen).toBe('map')
    expect(window.history.state).toEqual({ screen: 'map' })

    act(() => window.history.back())
    await waitFor(() => expect(result.current.screen).toBe('form'))
  })

  it('goes back through history from Edit, and adds one entry however often the map opens', async () => {
    const { result } = renderHook(() => usePhoneScreen())
    act(() => result.current.showMap())
    act(() => result.current.showMap())

    // One step back leaves the map entry: there was only one.
    act(() => result.current.showForm())
    await waitFor(() => expect(result.current.screen).toBe('form'))
    expect(window.history.state).toBeNull()
  })
})
