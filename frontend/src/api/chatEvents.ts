import type {
  Attempt,
  AttemptOutcome,
  ChatStreamEvent,
  ErrorEventData,
  Source,
  TimingsMs,
  UsageStep,
  UsageSummary,
} from '@/types/api'
import { SseParser, type SseFrame } from './sse'

const MALFORMED = 'Received malformed data from the server.'
const OUTCOMES: readonly string[] = ['ok', 'rate_limited', 'cooling', 'over_budget', 'error']

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function num(value: unknown, fallback = 0): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : fallback
}

function str(value: unknown): string | null {
  return typeof value === 'string' ? value : null
}

function parseJson(raw: string): unknown {
  try {
    return JSON.parse(raw)
  } catch {
    throw new Error(MALFORMED)
  }
}

function toSource(value: unknown): Source {
  if (!isRecord(value) || typeof value.path !== 'string') throw new Error(MALFORMED)
  return {
    n: num(value.n),
    path: value.path,
    start_line: num(value.start_line, 1),
    end_line: num(value.end_line, 1),
    symbol: str(value.symbol),
    language: str(value.language),
    kind: str(value.kind) ?? 'code',
    snippet: str(value.snippet) ?? '',
    url: str(value.url),
  }
}

function toAttempt(value: unknown): Attempt[] {
  if (!isRecord(value) || typeof value.model !== 'string') return []
  const outcome = typeof value.outcome === 'string' && OUTCOMES.includes(value.outcome)
  return [{ model: value.model, outcome: outcome ? (value.outcome as AttemptOutcome) : 'error' }]
}

function toStep(value: unknown): UsageStep {
  if (!isRecord(value)) throw new Error(MALFORMED)
  return {
    step: value.step === 'rewrite' ? 'rewrite' : 'answer',
    model: str(value.model) ?? 'unknown',
    input_tokens: num(value.input_tokens),
    output_tokens: num(value.output_tokens),
    estimated: value.estimated === true,
    latency_ms: typeof value.latency_ms === 'number' ? value.latency_ms : null,
    attempts: Array.isArray(value.attempts) ? value.attempts.flatMap(toAttempt) : [],
  }
}

export function toUsage(value: unknown): UsageSummary {
  if (!isRecord(value) || !isRecord(value.total)) throw new Error(MALFORMED)
  return {
    request_id: str(value.request_id) ?? '',
    steps: Array.isArray(value.steps) ? value.steps.map(toStep) : [],
    total: {
      input: num(value.total.input),
      output: num(value.total.output),
      total: num(value.total.total),
    },
  }
}

function toErrorData(value: unknown): ErrorEventData {
  if (isRecord(value) && typeof value.message === 'string') {
    return {
      code: str(value.code) ?? 'unknown',
      message: value.message,
      retry_after: typeof value.retry_after === 'number' ? value.retry_after : null,
    }
  }
  return { code: 'unknown', message: 'The server reported an error.', retry_after: null }
}

function toTimings(value: unknown): TimingsMs {
  if (!isRecord(value)) return {}
  const timings: TimingsMs = {}
  for (const key of ['rewrite', 'retrieve', 'generate', 'total'] as const) {
    if (typeof value[key] === 'number') timings[key] = value[key]
  }
  return timings
}

/** Converts a raw SSE frame to a typed chat event, or null for unknown events. */
export function toChatEvent(frame: SseFrame): ChatStreamEvent | null {
  const data = parseJson(frame.data)
  switch (frame.event) {
    case 'sources': {
      const list = isRecord(data) && Array.isArray(data.sources) ? data.sources : null
      if (!list) throw new Error(MALFORMED)
      return { event: 'sources', data: { sources: list.map(toSource) } }
    }
    case 'token':
      if (isRecord(data) && typeof data.text === 'string') {
        return { event: 'token', data: { text: data.text } }
      }
      throw new Error(MALFORMED)
    case 'usage':
      return { event: 'usage', data: { usage: toUsage(isRecord(data) ? data.usage : null) } }
    case 'done': {
      const record = isRecord(data) ? data : {}
      return {
        event: 'done',
        data: {
          usage: isRecord(record.usage) ? toUsage(record.usage) : null,
          timings_ms: toTimings(record.timings_ms),
          refused: record.refused === true,
        },
      }
    }
    case 'error':
      return { event: 'error', data: toErrorData(data) }
    default:
      return null
  }
}

/** Yields typed chat events from a streamed response body. */
export async function* readChatEvents(
  body: ReadableStream<Uint8Array>,
): AsyncGenerator<ChatStreamEvent> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  const parser = new SseParser()
  try {
    for (;;) {
      const { done, value } = await reader.read()
      const frames = done ? parser.flush() : parser.push(decoder.decode(value, { stream: true }))
      for (const frame of frames) {
        const event = toChatEvent(frame)
        if (event) yield event
      }
      if (done) return
    }
  } finally {
    await reader.cancel().catch(() => undefined)
  }
}
