const FALLBACK_MESSAGE = 'Something went wrong. Please try again.'
const FALLBACK_CODE = 'unknown'

export class ApiError extends Error {
  readonly code: string
  readonly status: number
  readonly retryAfter: number | null

  constructor(code: string, message: string, status = 0, retryAfter: number | null = null) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
    this.retryAfter = retryAfter
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function messageFromDetail(detail: unknown): string | null {
  if (typeof detail === 'string') return detail
  if (!Array.isArray(detail)) return null
  const messages = detail.flatMap((item) =>
    isRecord(item) && typeof item.msg === 'string' ? [item.msg] : [],
  )
  return messages.length > 0 ? messages.join('; ') : null
}

function parseBody(body: unknown): { code: string; message: string } | null {
  if (!isRecord(body)) return null
  if (isRecord(body.error) && typeof body.error.message === 'string') {
    const code = typeof body.error.code === 'string' ? body.error.code : FALLBACK_CODE
    return { code, message: body.error.message }
  }
  const detail = messageFromDetail(body.detail)
  return detail ? { code: FALLBACK_CODE, message: detail } : null
}

/**
 * Builds an ApiError from a non-2xx response: the API's `{"error": {code, message}}`
 * body, or FastAPI's `{"detail": ...}` fallback, or a status-based message.
 */
export async function readApiError(response: Response): Promise<ApiError> {
  try {
    const parsed = parseBody(await response.json())
    if (parsed) return new ApiError(parsed.code, parsed.message, response.status)
  } catch {
    // Non-JSON error bodies fall through to the status-based message.
  }
  return new ApiError(
    FALLBACK_CODE,
    `${FALLBACK_MESSAGE} (HTTP ${response.status})`,
    response.status,
  )
}
