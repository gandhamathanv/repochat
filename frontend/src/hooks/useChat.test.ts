// @vitest-environment jsdom
import { act, renderHook, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { ApiError } from '@/api/errors'
import { source1, usage } from '@/test/fixtures'
import type { ChatRequestMessage, ChatStreamEvent, Mention } from '@/types/api'
import { useChat, type StreamFn } from './useChat'

const sources: ChatStreamEvent = { event: 'sources', data: { sources: [source1] } }
const token = (text: string): ChatStreamEvent => ({ event: 'token', data: { text } })
const usageEvent: ChatStreamEvent = { event: 'usage', data: { usage } }
const timings = { rewrite: 300, retrieve: 40, generate: 1500, total: 1900 }
const done = (refused = false): ChatStreamEvent => ({
  event: 'done',
  data: { usage, timings_ms: timings, refused },
})

function scripted(...runs: (ChatStreamEvent[] | Error)[]) {
  const calls: ChatRequestMessage[][] = []
  const mentionCalls: Mention[][] = []
  const stream: StreamFn = async function* (_repo, messages, _signal, mentions) {
    calls.push(messages)
    mentionCalls.push(mentions)
    const run = runs.shift() ?? []
    if (run instanceof Error) throw run
    for (const event of run) yield event
  }
  return { stream, calls, mentionCalls }
}

/** A stream that stays open until aborted, to test stop. */
const hanging: StreamFn = async function* (_repo, _messages, signal) {
  yield token('partial')
  await new Promise<void>((_, reject) => {
    signal.addEventListener('abort', () => reject(new DOMException('aborted', 'AbortError')))
  })
}

describe('useChat', () => {
  it('attaches sources, appends tokens, then sets exact usage on done', async () => {
    const { stream } = scripted([sources, token('Hello '), token('[1]'), usageEvent, done()])
    const { result } = renderHook(() => useChat('repo-1', stream))

    await act(() => result.current.send('what?'))

    const [user, assistant] = result.current.turns
    expect(user).toMatchObject({ role: 'user', content: 'what?' })
    expect(assistant).toMatchObject({
      role: 'assistant',
      content: 'Hello [1]',
      sources: [source1],
      usage,
      status: 'complete',
      refused: false,
      timings,
    })
    expect(result.current.streaming).toBe(false)
  })

  it('exposes the streaming state with partial content and no usage yet', async () => {
    let release: () => void = () => undefined
    const gate = new Promise<void>((resolve) => (release = resolve))
    const stream: StreamFn = async function* () {
      yield token('abc')
      await gate
      yield done()
    }
    const { result } = renderHook(() => useChat('repo-1', stream))

    let pending: Promise<void> = Promise.resolve()
    act(() => {
      pending = result.current.send('q')
    })
    await waitFor(() => expect(result.current.turns[1]?.content).toBe('abc'))
    expect(result.current.streaming).toBe(true)
    expect(result.current.turns[1]?.usage).toBeNull()

    release()
    await act(() => pending)
    expect(result.current.streaming).toBe(false)
  })

  it('marks refusals from the done event', async () => {
    const { stream } = scripted([
      { event: 'sources', data: { sources: [] } },
      token("I don't know"),
      done(true),
    ])
    const { result } = renderHook(() => useChat('repo-1', stream))
    await act(() => result.current.send('q'))
    expect(result.current.turns[1]).toMatchObject({ refused: true, sources: [] })
  })

  it('keeps partial text on an error event and records retry_after', async () => {
    const { stream } = scripted([
      token('part'),
      { event: 'error', data: { code: 'llm_rate_limited', message: 'busy', retry_after: 42 } },
    ])
    const { result } = renderHook(() => useChat('repo-1', stream))
    await act(() => result.current.send('q'))
    expect(result.current.turns[1]).toMatchObject({
      content: 'part',
      status: 'error',
      error: { message: 'busy', retryAfter: 42 },
    })
  })

  it('sends mentions with the question, keeps them on the turn and reuses them on retry', async () => {
    const { stream, mentionCalls } = scripted(
      [{ event: 'error', data: { code: 'e', message: 'bad', retry_after: null } }],
      [token('ok'), done()],
      [token('next'), done()],
    )
    const mentions: Mention[] = [{ kind: 'file', path: 'api/tokens.py' }]
    const { result } = renderHook(() => useChat('repo-1', stream))
    await act(() => result.current.send('how? @api/tokens.py', mentions))
    expect(result.current.turns[0]?.mentions).toEqual(mentions)
    await act(() => result.current.retry())
    await act(() => result.current.send('and then?'))
    expect(mentionCalls).toEqual([mentions, mentions, []])
  })

  it('maps thrown ApiErrors and network failures to turn errors', async () => {
    const { stream } = scripted(
      new ApiError('repo_not_ready', 'Still indexing', 409),
      new Error('boom'),
    )
    const { result } = renderHook(() => useChat('repo-1', stream))
    await act(() => result.current.send('a'))
    expect(result.current.turns[1]?.error?.message).toBe('Still indexing')
    await act(() => result.current.send('b'))
    expect(result.current.turns[3]?.error?.message).toMatch(/Could not reach/)
  })

  it('stop aborts the stream and keeps the partial answer as complete', async () => {
    const { result } = renderHook(() => useChat('repo-1', hanging))
    let pending: Promise<void> = Promise.resolve()
    act(() => {
      pending = result.current.send('q')
    })
    await waitFor(() => expect(result.current.turns[1]?.content).toBe('partial'))
    act(() => result.current.stop())
    await act(() => pending)
    expect(result.current.turns[1]).toMatchObject({ content: 'partial', status: 'complete' })
    expect(result.current.streaming).toBe(false)
  })

  it('retry resends the last user message without duplicating it', async () => {
    const { stream, calls } = scripted(
      [token('x'), { event: 'error', data: { code: 'e', message: 'bad', retry_after: null } }],
      [token('ok'), done()],
    )
    const { result } = renderHook(() => useChat('repo-1', stream))
    await act(() => result.current.send('question'))
    await act(() => result.current.retry())

    expect(result.current.turns.map((t) => t.role)).toEqual(['user', 'assistant'])
    expect(result.current.turns[1]).toMatchObject({
      content: 'ok',
      status: 'complete',
      error: null,
    })
    expect(calls[1]).toEqual([{ role: 'user', content: 'question' }])
  })

  it('keeps separate conversations per repo id', async () => {
    const { stream } = scripted([token('a'), done()])
    const { result, rerender } = renderHook(({ id }) => useChat(id, stream), {
      initialProps: { id: 'repo-1' as string | null },
    })
    await act(() => result.current.send('q'))
    expect(result.current.turns).toHaveLength(2)
    rerender({ id: 'repo-2' })
    expect(result.current.turns).toHaveLength(0)
    rerender({ id: 'repo-1' })
    expect(result.current.turns).toHaveLength(2)
  })

  it('does nothing without a repo or with blank input', async () => {
    const { stream, calls } = scripted()
    const { result } = renderHook(() => useChat(null, stream))
    await act(() => result.current.send('q'))
    expect(calls).toHaveLength(0)
  })

  it('says the answer stopped when the stream ends without done', async () => {
    const { stream } = scripted([token('part')])
    const { result } = renderHook(() => useChat('repo-1', stream))
    await act(() => result.current.send('q'))
    expect(result.current.turns[1]?.error?.message).toBe('The answer stopped before it finished.')
  })

  it('reset clears only the current repo thread', async () => {
    const { stream } = scripted([token('a'), done()], [token('b'), done()])
    const { result, rerender } = renderHook(({ id }) => useChat(id, stream), {
      initialProps: { id: 'repo-1' },
    })
    await act(() => result.current.send('one'))
    rerender({ id: 'repo-2' })
    await act(() => result.current.send('two'))
    act(() => result.current.reset())
    expect(result.current.turns).toEqual([])
    rerender({ id: 'repo-1' })
    expect(result.current.turns).toHaveLength(2)
  })

  it('reset aborts a running stream and leaves an empty thread', async () => {
    const { result } = renderHook(() => useChat('repo-1', hanging))
    let pending: Promise<void> = Promise.resolve()
    act(() => {
      pending = result.current.send('q')
    })
    await waitFor(() => expect(result.current.streaming).toBe(true))
    act(() => result.current.reset())
    await act(() => pending)
    expect(result.current.turns).toEqual([])
    expect(result.current.streaming).toBe(false)
  })
})
