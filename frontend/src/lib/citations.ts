import type { Source } from '@/types/api'

export type Segment = { kind: 'text'; text: string } | { kind: 'citation'; n: number }

const MARKER = /\[\d+(?:\s*,\s*\d+)*\]/g
const PARTIAL_MARKER_TAIL = /^\[[\d,\s]*$/

/** Cuts an unfinished trailing marker (and the whitespace before it) in linear time. */
function stripPartialMarker(text: string): string {
  const open = text.lastIndexOf('[')
  if (open === -1 || !PARTIAL_MARKER_TAIL.test(text.slice(open))) return text
  return text.slice(0, open).trimEnd()
}

/**
 * Splits text into plain and citation segments, mirroring the backend citation guard:
 * `[1, 2]` groups become separate citations, and any number without a matching source
 * is dropped (the answer streams before the backend validates it). While `streaming`,
 * an unfinished trailing `[` / `[1` is hidden so it does not flash as text.
 */
export function splitCitations(
  text: string,
  sources: readonly Source[],
  streaming = false,
): Segment[] {
  const known = new Set(sources.map((source) => source.n))
  const segments: Segment[] = []
  let pending = ''
  const flush = (): void => {
    if (pending) segments.push({ kind: 'text', text: pending })
    pending = ''
  }
  let cursor = 0
  for (const match of text.matchAll(MARKER)) {
    const numbers = match[0].match(/\d+/g)?.map(Number) ?? []
    const valid = numbers.filter((n) => known.has(n))
    pending += text.slice(cursor, match.index)
    cursor = match.index + match[0].length
    if (valid.length === 0) {
      pending = pending.replace(/[ \t]+$/, '')
      continue
    }
    flush()
    for (const n of valid) segments.push({ kind: 'citation', n })
  }
  pending += text.slice(cursor)
  if (streaming) pending = stripPartialMarker(pending)
  flush()
  return segments
}

export function formatLocation(source: Pick<Source, 'path' | 'start_line' | 'end_line'>): string {
  const { path, start_line: start, end_line: end } = source
  return start === end ? `${path}:${start}` : `${path}:${start}-${end}`
}
