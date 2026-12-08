import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { ErrorBoundary, type FallbackProps } from './ErrorBoundary'

function Fallback({ error, reset }: FallbackProps) {
  return (
    <button type="button" onClick={reset}>
      Failed: {error.message}
    </button>
  )
}

describe('ErrorBoundary', () => {
  beforeEach(() => vi.spyOn(console, 'error').mockImplementation(() => {}))
  afterEach(() => vi.restoreAllMocks())

  it('shows the fallback instead of a child that throws, and keeps its siblings', () => {
    function Broken(): never {
      throw new Error('boom')
    }
    render(
      <>
        <p>Planner</p>
        <ErrorBoundary FallbackComponent={Fallback}>
          <Broken />
        </ErrorBoundary>
      </>,
    )
    expect(screen.getByRole('button', { name: 'Failed: boom' })).toBeInTheDocument()
    expect(screen.getByText('Planner')).toBeInTheDocument()
  })

  it('wraps a thrown non-Error so the fallback always gets a message', () => {
    function Broken(): never {
      // oxlint-disable-next-line no-throw-literal -- what this test is about
      throw 'plain string'
    }
    render(
      <ErrorBoundary FallbackComponent={Fallback}>
        <Broken />
      </ErrorBoundary>,
    )
    expect(screen.getByRole('button', { name: 'Failed: plain string' })).toBeInTheDocument()
  })

  it('calls onReset, then renders the children again', async () => {
    let fail = true
    function Flaky() {
      if (fail) throw new Error('once')
      return <p>Recovered</p>
    }
    const onReset = vi.fn<() => void>(() => {
      fail = false
    })
    render(
      <ErrorBoundary FallbackComponent={Fallback} onReset={onReset}>
        <Flaky />
      </ErrorBoundary>,
    )
    await userEvent.click(screen.getByRole('button', { name: 'Failed: once' }))
    expect(onReset).toHaveBeenCalledOnce()
    expect(screen.getByText('Recovered')).toBeInTheDocument()
  })
})
