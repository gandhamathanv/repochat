import { afterEach, describe, expect, it, vi } from 'vitest'
import type { ChatStreamEvent } from '@/types/api'
import {
  UPLOAD_CSRF_HEADER,
  UPLOAD_CSRF_VALUE,
  createRepoFromUrl,
  deleteRepo,
  getFileContent,
  listRepoFiles,
  streamChat,
  uploadRepoZip,
} from './client'
import { ApiError } from './errors'

const encoder = new TextEncoder()

function sseResponse(chunks: string[]): Response {
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk))
      controller.close()
    },
  })
  return new Response(body, { status: 200 })
}

function frame(event: string, data: unknown): string {
  return `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`
}

async function collect(iterable: AsyncIterable<ChatStreamEvent>): Promise<ChatStreamEvent[]> {
  const events: ChatStreamEvent[] = []
  for await (const event of iterable) events.push(event)
  return events
}

const usagePayload = {
  request_id: 'r1',
  steps: [
    {
      step: 'answer',
      model: 'm',
      input_tokens: 5,
      output_tokens: 7,
      estimated: true,
      latency_ms: null,
      attempts: [{ model: 'm', outcome: 'ok' }],
    },
  ],
  total: { input: 5, output: 7, total: 12 },
}

afterEach(() => vi.unstubAllGlobals())

describe('streamChat', () => {
  it('parses all five event types and posts the repo id with messages', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      sseResponse([
        frame('sources', {
          sources: [
            {
              n: 1,
              path: 'a.py',
              start_line: 1,
              end_line: 2,
              symbol: null,
              language: 'python',
              kind: 'code',
              snippet: 'x',
              url: null,
            },
          ],
        }),
        frame('token', { text: 'Hi ' }),
        frame('usage', { usage: usagePayload }),
        frame('done', { usage: usagePayload, timings_ms: { total: 9 }, refused: false }),
        frame('error', { code: 'llm_rate_limited', message: 'busy', retry_after: 42 }),
      ]),
    )
    vi.stubGlobal('fetch', fetchMock)

    const events = await collect(
      streamChat('repo-1', [{ role: 'user', content: 'q' }], new AbortController().signal),
    )

    expect(events.map((e) => e.event)).toEqual(['sources', 'token', 'usage', 'done', 'error'])
    expect(events[0]).toMatchObject({ data: { sources: [{ n: 1, path: 'a.py', url: null }] } })
    expect(events[2]).toMatchObject({
      data: { usage: { total: { total: 12 }, steps: [{ estimated: true }] } },
    })
    expect(events[3]).toMatchObject({ data: { refused: false, timings_ms: { total: 9 } } })
    expect(events[4]).toMatchObject({ data: { code: 'llm_rate_limited', retry_after: 42 } })
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('/api/chat')
    expect(JSON.parse(String(init.body))).toEqual({
      repo_id: 'repo-1',
      messages: [{ role: 'user', content: 'q' }],
    })
  })

  it('includes mentions in the request only when there are some', async () => {
    const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(sseResponse([])))
    vi.stubGlobal('fetch', fetchMock)
    const mentions = [{ kind: 'file' as const, path: 'api/tokens.py' }]
    await collect(streamChat('r', [], new AbortController().signal, mentions))
    await collect(streamChat('r', [], new AbortController().signal))
    const bodies = fetchMock.mock.calls.map(([, init]) =>
      JSON.parse(String((init as RequestInit).body)),
    )
    expect(bodies[0]).toEqual({ repo_id: 'r', messages: [], mentions })
    expect(bodies[1]).toEqual({ repo_id: 'r', messages: [] })
  })

  it('handles frames split across chunks and a null done usage', async () => {
    const whole = frame('done', { usage: null, timings_ms: {}, refused: true })
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(sseResponse([whole.slice(0, 12), whole.slice(12)])),
    )
    const events = await collect(streamChat('r', [], new AbortController().signal))
    expect(events).toEqual([
      { event: 'done', data: { usage: null, timings_ms: {}, refused: true } },
    ])
  })

  it('rejects with a typed ApiError built from the error body', async () => {
    const body = { error: { code: 'repo_not_ready', message: 'Still indexing' } }
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status: 409 })),
    )
    const error = await collect(streamChat('r', [], new AbortController().signal)).catch(
      (e: unknown) => e,
    )
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ code: 'repo_not_ready', message: 'Still indexing', status: 409 })
  })

  it('maps network failures to a network_error ApiError', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    const error = await collect(streamChat('r', [], new AbortController().signal)).catch(
      (e: unknown) => e,
    )
    expect(error).toMatchObject({ code: 'network_error' })
  })
})

describe('repo endpoints', () => {
  it('lists the indexed files of a repo', async () => {
    const files = [{ path: 'api/tokens.py', language: 'python', chunk_count: 3 }]
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ files })))
    vi.stubGlobal('fetch', fetchMock)
    expect(await listRepoFiles('a b')).toEqual(files)
    expect(fetchMock.mock.calls[0]?.[0]).toBe('/api/repos/a%20b/files')
  })

  it('surfaces a 409 from the files endpoint as an ApiError', async () => {
    const body = { error: { code: 'repo_not_ready', message: 'Still indexing' } }
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status: 409 })),
    )
    await expect(listRepoFiles('r')).rejects.toMatchObject({ code: 'repo_not_ready' })
  })

  it('fetches a file with the path url-encoded', async () => {
    const file = { path: 'a b/c.py', language: 'python', line_count: 1, content: 'x\n', url: null }
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify(file)))
    vi.stubGlobal('fetch', fetchMock)
    expect(await getFileContent('r 1', 'a b/c.py')).toEqual(file)
    expect(fetchMock.mock.calls[0]?.[0]).toBe('/api/repos/r%201/files/content?path=a+b%2Fc.py')
  })

  it('surfaces file_not_found from the content endpoint', async () => {
    const body = { error: { code: 'file_not_found', message: 'File not found.' } }
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status: 404 })),
    )
    await expect(getFileContent('r', 'a.py')).rejects.toMatchObject({
      code: 'file_not_found',
      status: 404,
    })
  })

  it('uploads a zip as multipart with file and optional name', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response('{"id":"x"}', { status: 202 }))
    vi.stubGlobal('fetch', fetchMock)
    await uploadRepoZip(new File(['z'], 'repo.zip'), 'My repo')
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    const form = init.body as FormData
    expect(url).toBe('/api/repos/upload')
    expect((form.get('file') as File).name).toBe('repo.zip')
    expect(form.get('name')).toBe('My repo')
    expect(new Headers(init.headers).get(UPLOAD_CSRF_HEADER)).toBe(UPLOAD_CSRF_VALUE)
    expect(UPLOAD_CSRF_HEADER).toBe('X-Requested-With')
    expect(UPLOAD_CSRF_VALUE).toBe('codedocs')
  })

  it('posts the GitHub url as json', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response('{"id":"x"}', { status: 202 }))
    vi.stubGlobal('fetch', fetchMock)
    await createRepoFromUrl('https://github.com/o/r')
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(JSON.parse(String(init.body))).toEqual({ url: 'https://github.com/o/r' })
  })

  it('treats 204 delete as success and surfaces error bodies', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(new Response(null, { status: 204 })))
    await expect(deleteRepo('a')).resolves.toBeUndefined()
    const body = { error: { code: 'not_found', message: 'No such repo' } }
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status: 404 })),
    )
    await expect(deleteRepo('a')).rejects.toMatchObject({ code: 'not_found' })
  })
})
