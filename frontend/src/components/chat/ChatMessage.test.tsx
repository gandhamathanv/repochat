// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import type { ChatTurn } from '@/hooks/useChat'
import { source1, usage } from '@/test/fixtures'
import { ChatMessage } from './ChatMessage'

class StubObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}

beforeAll(() => {
  vi.stubGlobal('ResizeObserver', StubObserver)
  vi.stubGlobal('IntersectionObserver', StubObserver)
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: false,
    media: query,
    addEventListener() {},
    removeEventListener() {},
  }))
})

afterEach(cleanup)

function turn(overrides: Partial<ChatTurn> = {}): ChatTurn {
  return {
    id: 't1',
    role: 'assistant',
    content: 'Uses [1].',
    mentions: [],
    sources: [source1],
    usage: null,
    timings: null,
    status: 'complete',
    refused: false,
    error: null,
    ...overrides,
  }
}

function renderMessage(t: ChatTurn, canRetry = true) {
  const onOpenSource = vi.fn()
  const onRetry = vi.fn()
  const onAsk = vi.fn()
  render(
    <ChatMessage
      turn={t}
      canRetry={canRetry}
      onOpenSource={onOpenSource}
      onRetry={onRetry}
      onAsk={onAsk}
      canAsk
    />,
  )
  return { onOpenSource, onRetry, onAsk }
}

const MARKER_NAME = 'Source 1: app/api/users.py:10-40'

describe('ChatMessage', () => {
  it('renders [n] as a clickable citation and lists sources', () => {
    const { onOpenSource } = renderMessage(turn())
    fireEvent.click(screen.getByRole('button', { name: MARKER_NAME }))
    expect(onOpenSource).toHaveBeenCalledWith(source1, [source1])
    expect(screen.getByRole('region', { name: 'Sources' })).toBeTruthy()
  })

  it('shows the mentions of a user turn as badges', () => {
    renderMessage(
      turn({
        role: 'user',
        content: 'explain @api/tokens.py and @api',
        sources: [],
        mentions: [
          { kind: 'file', path: 'api/tokens.py' },
          { kind: 'folder', path: 'api' },
        ],
      }),
    )
    const list = screen.getByRole('list', { name: 'Mentioned files and folders' })
    expect(
      within(list)
        .getAllByRole('listitem')
        .map((li) => li.textContent),
    ).toEqual(['File api/tokens.py', 'Folder api'])
  })

  it('keeps the citation marker while the answer is still streaming', () => {
    renderMessage(turn({ status: 'streaming' }))
    expect(screen.getByRole('button', { name: MARKER_NAME })).toBeTruthy()
    expect(screen.queryByRole('region', { name: 'Sources' })).toBeNull()
  })

  it('leaves [n] without a matching source as plain text', () => {
    renderMessage(turn({ content: 'Array a[5] only.' }))
    expect(screen.queryByRole('button', { name: /^Source/ })).toBeNull()
  })

  it('shows refusals as a muted note without sources', () => {
    renderMessage(
      turn({ refused: true, sources: [], content: "I don't know from the indexed code." }),
    )
    expect(screen.getByRole('note').textContent).toContain("I don't know")
    expect(screen.queryByRole('region', { name: 'Sources' })).toBeNull()
  })

  it('shows the retry countdown and disables Retry while waiting', () => {
    renderMessage(
      turn({ status: 'error', error: { message: 'All models are busy.', retryAfter: 42 } }),
    )
    const alert = screen.getByRole('alert')
    expect(alert.textContent).toContain('All models are busy.')
    const retry = screen.getByRole('button', { name: 'Retry in 42s' }) as HTMLButtonElement
    expect(retry.disabled).toBe(true)
  })

  it('counts the retry button down and enables it at zero', () => {
    vi.useFakeTimers()
    try {
      const { onRetry } = renderMessage(
        turn({ status: 'error', error: { message: 'All models are busy.', retryAfter: 2 } }),
      )
      expect(screen.getByRole('button', { name: 'Retry in 2s' })).toBeTruthy()
      act(() => {
        vi.advanceTimersByTime(1000)
      })
      expect(screen.getByRole('button', { name: 'Retry in 1s' })).toBeTruthy()
      act(() => {
        vi.advanceTimersByTime(1000)
      })
      const retry = screen.getByRole('button', { name: 'Retry' }) as HTMLButtonElement
      expect(retry.disabled).toBe(false)
      fireEvent.click(retry)
      expect(onRetry).toHaveBeenCalled()
    } finally {
      vi.useRealTimers()
    }
  })

  it('keeps the refusal text and offers a way forward with example questions', () => {
    const { onAsk } = renderMessage(
      turn({ refused: true, sources: [], content: "I don't know from the indexed code." }),
    )
    expect(screen.getByRole('note').textContent).toBe("I don't know from the indexed code.")
    expect(screen.getByText(/Try naming a file with @/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: /What API endpoints/ }))
    expect(onAsk).toHaveBeenCalledWith('What API endpoints does it expose?')
    expect(screen.getByRole('button', { name: /main dependencies/ })).toBeTruthy()
    expect(screen.queryByRole('button', { name: /authentication/ })).toBeNull()
  })

  it('hides the usage pill for a refusal that used no tokens', () => {
    const zero = { ...usage, steps: [], total: { input: 0, output: 0, total: 0 } }
    renderMessage(turn({ refused: true, sources: [], content: 'No.', usage: zero }))
    expect(screen.queryByTestId('usage-chip')).toBeNull()
    expect(screen.queryByText(/sources?$/)).toBeNull()
  })

  it('enables Retry when there is no wait and calls onRetry', () => {
    const { onRetry } = renderMessage(
      turn({ status: 'error', error: { message: 'Boom', retryAfter: null } }),
    )
    fireEvent.click(screen.getByRole('button', { name: /Retry/ }))
    expect(onRetry).toHaveBeenCalled()
  })

  it('shows a status loader labelled by progress while waiting for the first token', () => {
    renderMessage(turn({ status: 'streaming', content: '', sources: [] }))
    expect(screen.getByRole('status').textContent).toContain('Searching the code')
    cleanup()
    renderMessage(turn({ status: 'streaming', content: '' }))
    expect(screen.getByRole('status').textContent).toContain('Writing the answer')
  })

  it('offers the thinking trace once the answer completes with timings', () => {
    renderMessage(turn({ timings: { retrieve: 40, generate: 1500, total: 1900 } }))
    expect(screen.getByRole('button', { name: 'Worked for 1.9s' })).toBeTruthy()
  })

  it('has no thinking trace without timings', () => {
    renderMessage(turn())
    expect(screen.queryByRole('button', { name: /Worked/ })).toBeNull()
  })

  it('regenerates from the action row on the latest answer', () => {
    const { onRetry } = renderMessage(turn())
    fireEvent.click(screen.getByRole('button', { name: 'Regenerate answer' }))
    expect(onRetry).toHaveBeenCalled()
  })

  it('does not offer regenerate on an older answer or next to an error retry', () => {
    renderMessage(turn(), false)
    expect(screen.queryByRole('button', { name: 'Regenerate answer' })).toBeNull()
    cleanup()
    renderMessage(turn({ status: 'error', error: { message: 'Boom', retryAfter: null } }))
    expect(screen.queryByRole('button', { name: 'Regenerate answer' })).toBeNull()
    expect(screen.getAllByRole('button', { name: /Retry/ })).toHaveLength(1)
  })

  it('opens a source from its card', () => {
    const { onOpenSource } = renderMessage(turn())
    fireEvent.click(screen.getByRole('button', { name: 'Open source 1: app/api/users.py:10-40' }))
    expect(onOpenSource).toHaveBeenCalledWith(source1, [source1])
  })
})
