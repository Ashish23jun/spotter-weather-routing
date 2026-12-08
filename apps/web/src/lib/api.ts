import type { ApiErrorBody } from '@spotter/api-client'

/** Every failure the UI can show: API errors (design doc §10.4) plus network failures. */
export class ApiError extends Error {
  readonly code: string
  readonly status: number
  readonly field: string | undefined
  /** One message per invalid field (VALIDATION_ERROR only). */
  readonly fields: Readonly<Record<string, string>>
  /** Seconds to wait, from the Retry-After header (rate limits). */
  readonly retryAfterS: number | undefined

  constructor(
    code: string,
    message: string,
    options: {
      status?: number
      field?: string
      fields?: Record<string, string>
      retryAfterS?: number
    } = {},
  ) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = options.status ?? 0
    this.field = options.field
    this.fields = options.fields ?? (options.field ? { [options.field]: message } : {})
    this.retryAfterS = options.retryAfterS
  }

  /** Errors worth retrying as-is (the request was fine; something upstream was not). */
  get isTransient(): boolean {
    return this.status === 0 || this.status >= 500
  }
}

function isErrorBody(value: unknown): value is ApiErrorBody {
  if (typeof value !== 'object' || value === null || !('error' in value)) return false
  const error = (value as { error: unknown }).error
  return (
    typeof error === 'object' &&
    error !== null &&
    typeof (error as { code?: unknown }).code === 'string' &&
    typeof (error as { message?: unknown }).message === 'string'
  )
}

function retryAfter(response: Response): number | undefined {
  const value = Number(response.headers.get('Retry-After'))
  return Number.isFinite(value) && value > 0 ? value : undefined
}

async function toApiError(response: Response): Promise<ApiError> {
  let body: unknown = null
  try {
    body = await response.json()
  } catch {
    // Not JSON (for example a proxy's HTML error page): fall through to a generic message.
  }
  if (isErrorBody(body)) {
    const { code, message, field, fields } = body.error
    return new ApiError(code, message, {
      status: response.status,
      field,
      fields,
      retryAfterS: retryAfter(response),
    })
  }
  return new ApiError('HTTP_ERROR', `The server answered with HTTP ${response.status}.`, {
    status: response.status,
  })
}

/** JSON request to the API (same origin; Vite proxies /api in development). */
export async function apiRequest<T>(
  path: string,
  init: { method?: 'GET' | 'POST'; body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, {
      method: init.method ?? 'GET',
      headers: init.body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
      signal: init.signal,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError('NETWORK_ERROR', 'Could not reach the server. Check your connection.')
  }
  if (!response.ok) throw await toApiError(response)
  return (await response.json()) as T
}
