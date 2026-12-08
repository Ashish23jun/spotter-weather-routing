import { jsonResponse } from '../test/fixtures'
import { ApiError, apiRequest } from './api'

afterEach(() => vi.unstubAllGlobals())

function stubFetch(impl: () => Promise<Response>) {
  vi.stubGlobal('fetch', vi.fn<typeof fetch>(impl))
}

describe('apiRequest', () => {
  it('returns parsed JSON and sends JSON bodies', async () => {
    const fetchMock = vi.fn<typeof fetch>(async () => jsonResponse({ ok: true }))
    vi.stubGlobal('fetch', fetchMock)
    await expect(apiRequest('/api/x', { method: 'POST', body: { a: 1 } })).resolves.toEqual({
      ok: true,
    })
    const init = fetchMock.mock.calls[0]?.[1]
    expect(init?.body).toBe('{"a":1}')
    expect(init?.headers).toEqual({ 'Content-Type': 'application/json' })
  })

  it('turns the error envelope into an ApiError with field errors', async () => {
    stubFetch(async () =>
      jsonResponse(
        {
          error: {
            code: 'VALIDATION_ERROR',
            message: 'Bad load.',
            field: 'load_lb',
            fields: { load_lb: 'Bad load.' },
          },
        },
        400,
      ),
    )
    const error = await apiRequest('/api/x').catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ code: 'VALIDATION_ERROR', status: 400, field: 'load_lb' })
    expect((error as ApiError).fields).toEqual({ load_lb: 'Bad load.' })
    expect((error as ApiError).isTransient).toBe(false)
  })

  it('reads Retry-After on rate limits', async () => {
    stubFetch(async () =>
      jsonResponse({ error: { code: 'UPSTREAM_RATE_LIMITED', message: 'Busy.' } }, 503, {
        'Retry-After': '42',
      }),
    )
    const error = (await apiRequest('/api/x').catch((e: unknown) => e)) as ApiError
    expect(error.retryAfterS).toBe(42)
    expect(error.isTransient).toBe(true)
  })

  it('handles non-JSON error pages', async () => {
    stubFetch(async () => new Response('<html>Bad gateway</html>', { status: 502 }))
    await expect(apiRequest('/api/x')).rejects.toMatchObject({ code: 'HTTP_ERROR', status: 502 })
  })

  it('reports network failures but lets aborts through', async () => {
    stubFetch(async () => {
      throw new TypeError('Failed to fetch')
    })
    await expect(apiRequest('/api/x')).rejects.toMatchObject({ code: 'NETWORK_ERROR' })

    stubFetch(async () => {
      throw new DOMException('aborted', 'AbortError')
    })
    await expect(apiRequest('/api/x')).rejects.toMatchObject({ name: 'AbortError' })
  })
})
