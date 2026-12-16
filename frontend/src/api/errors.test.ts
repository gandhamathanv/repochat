import { describe, expect, it } from 'vitest'
import { readApiError } from './errors'

function jsonResponse(body: unknown, status: number): Response {
  return new Response(JSON.stringify(body), { status })
}

describe('readApiError messages', () => {
  it('reads the API error envelope', async () => {
    const response = jsonResponse({ error: { code: 'X', message: 'Too big' } }, 413)
    expect((await readApiError(response)).message).toBe('Too big')
  })

  it('reads a string detail', async () => {
    expect((await readApiError(jsonResponse({ detail: 'Not found' }, 404))).message).toBe(
      'Not found',
    )
  })

  it('joins msg fields from a FastAPI validation detail array', async () => {
    const response = jsonResponse(
      { detail: [{ msg: 'Field required' }, { msg: 'Too short' }] },
      422,
    )
    expect((await readApiError(response)).message).toBe('Field required; Too short')
  })

  it('falls back to the status for unusable bodies', async () => {
    expect((await readApiError(jsonResponse({ detail: [{}] }, 422))).message).toContain('HTTP 422')
    expect((await readApiError(new Response('<html>', { status: 502 }))).message).toContain(
      'HTTP 502',
    )
  })
})

describe('readApiError', () => {
  it('keeps code, message and status from the envelope', async () => {
    const error = await readApiError(
      jsonResponse({ error: { code: 'repo_not_ready', message: 'Still indexing' } }, 409),
    )
    expect(error).toMatchObject({ code: 'repo_not_ready', message: 'Still indexing', status: 409 })
  })

  it('uses the unknown code for FastAPI detail bodies', async () => {
    const error = await readApiError(jsonResponse({ detail: 'Nope' }, 404))
    expect(error).toMatchObject({ code: 'unknown', message: 'Nope', status: 404 })
  })
})
