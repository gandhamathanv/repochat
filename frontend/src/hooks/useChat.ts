import { useCallback, useRef, useState } from 'react'
import { streamChat } from '@/api/client'
import { ApiError } from '@/api/errors'
import type {
  ChatRequestMessage,
  ChatRole,
  ChatStreamEvent,
  Mention,
  Source,
  TimingsMs,
  UsageSummary,
} from '@/types/api'

export type TurnStatus = 'streaming' | 'complete' | 'error'

export interface TurnError {
  message: string
  retryAfter: number | null
}

export interface ChatTurn {
  id: string
  role: ChatRole
  content: string
  mentions: Mention[]
  sources: Source[]
  usage: UsageSummary | null
  /** Per-stage timings from the `done` event; null until the answer completes. */
  timings: TimingsMs | null
  status: TurnStatus
  refused: boolean
  error: TurnError | null
}

export type StreamFn = (
  repoId: string,
  messages: ChatRequestMessage[],
  signal: AbortSignal,
  mentions: Mention[],
) => AsyncIterable<ChatStreamEvent>

const STOPPED_EARLY = 'The answer stopped before it finished.'
const NETWORK_ERROR = 'Could not reach the server. Please try again.'

function newTurn(
  role: ChatRole,
  content: string,
  status: TurnStatus,
  mentions: Mention[] = [],
): ChatTurn {
  return {
    id: crypto.randomUUID(),
    role,
    content,
    mentions,
    sources: [],
    usage: null,
    timings: null,
    status,
    refused: false,
    error: null,
  }
}

function toTurnError(caught: unknown): TurnError {
  if (caught instanceof ApiError) return { message: caught.message, retryAfter: caught.retryAfter }
  return { message: NETWORK_ERROR, retryAfter: null }
}

function applyEvent(turn: ChatTurn, event: ChatStreamEvent): ChatTurn {
  switch (event.event) {
    case 'sources':
      return { ...turn, sources: event.data.sources }
    case 'token':
      return { ...turn, content: turn.content + event.data.text }
    case 'usage':
      return { ...turn, usage: event.data.usage }
    case 'done':
      return {
        ...turn,
        usage: event.data.usage ?? turn.usage,
        timings: event.data.timings_ms,
        refused: event.data.refused,
        status: 'complete',
      }
    case 'error':
      return {
        ...turn,
        status: 'error',
        error: { message: event.data.message, retryAfter: event.data.retry_after },
      }
  }
}

function toRequest(turns: ChatTurn[]): ChatRequestMessage[] {
  return turns
    .filter((turn) => turn.content.trim() !== '')
    .map(({ role, content }) => ({ role, content }))
}

/** Mentions apply to the question being asked, i.e. the last user turn. */
function pendingMentions(history: ChatTurn[]): Mention[] {
  return history.findLast((turn) => turn.role === 'user')?.mentions ?? []
}

/** Per-repo conversations held in memory; each repo keeps its own thread and stream. */
export function useChat(repoId: string | null, stream: StreamFn = streamChat) {
  const [threads, setThreads] = useState<Record<string, ChatTurn[]>>({})
  const threadsRef = useRef<Record<string, ChatTurn[]>>({})
  const controllers = useRef<Record<string, AbortController>>({})

  const commit = useCallback((id: string, turns: ChatTurn[]) => {
    threadsRef.current = { ...threadsRef.current, [id]: turns }
    setThreads(threadsRef.current)
  }, [])

  const patchTurn = useCallback(
    (id: string, turnId: string, patch: (turn: ChatTurn) => ChatTurn) => {
      const turns = threadsRef.current[id] ?? []
      commit(
        id,
        turns.map((turn) => (turn.id === turnId ? patch(turn) : turn)),
      )
    },
    [commit],
  )

  const run = useCallback(
    async (id: string, history: ChatTurn[]) => {
      const assistant = newTurn('assistant', '', 'streaming')
      const controller = new AbortController()
      controllers.current[id] = controller
      commit(id, [...history, assistant])
      try {
        for await (const event of stream(
          id,
          toRequest(history),
          controller.signal,
          pendingMentions(history),
        )) {
          patchTurn(id, assistant.id, (turn) => applyEvent(turn, event))
        }
        patchTurn(id, assistant.id, (turn) =>
          turn.status === 'streaming'
            ? {
                ...turn,
                status: 'error',
                error: { message: STOPPED_EARLY, retryAfter: null },
              }
            : turn,
        )
      } catch (caught) {
        if (controller.signal.aborted) {
          patchTurn(id, assistant.id, (turn) => ({ ...turn, status: 'complete' }))
        } else {
          patchTurn(id, assistant.id, (turn) => ({
            ...turn,
            status: 'error',
            error: toTurnError(caught),
          }))
        }
      } finally {
        delete controllers.current[id]
      }
    },
    [commit, patchTurn, stream],
  )

  const send = useCallback(
    async (text: string, mentions: Mention[] = []) => {
      const content = text.trim()
      if (!repoId || !content || controllers.current[repoId]) return
      const history = [
        ...(threadsRef.current[repoId] ?? []),
        newTurn('user', content, 'complete', mentions),
      ]
      await run(repoId, history)
    },
    [repoId, run],
  )

  const retry = useCallback(async () => {
    if (!repoId || controllers.current[repoId]) return
    const turns = threadsRef.current[repoId] ?? []
    const lastUser = turns.findLastIndex((turn) => turn.role === 'user')
    if (lastUser === -1) return
    await run(repoId, turns.slice(0, lastUser + 1))
  }, [repoId, run])

  const stop = useCallback(() => {
    if (repoId) controllers.current[repoId]?.abort()
  }, [repoId])

  const reset = useCallback(() => {
    if (!repoId) return
    controllers.current[repoId]?.abort()
    commit(repoId, [])
  }, [repoId, commit])

  const turns = repoId ? (threads[repoId] ?? []) : []
  const streaming = turns.some((turn) => turn.status === 'streaming')
  return { turns, streaming, send, retry, stop, reset }
}
