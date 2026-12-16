export interface SseFrame {
  event: string
  data: string
}

const DEFAULT_EVENT = 'message'

function parseFrame(raw: string): SseFrame | null {
  let event = DEFAULT_EVENT
  const dataLines: string[] = []
  for (const line of raw.split('\n')) {
    if (line === '' || line.startsWith(':')) continue
    const separator = line.indexOf(':')
    const field = separator === -1 ? line : line.slice(0, separator)
    const value = separator === -1 ? '' : line.slice(separator + 1).replace(/^ /, '')
    if (field === 'event') event = value
    else if (field === 'data') dataLines.push(value)
  }
  return dataLines.length === 0 ? null : { event, data: dataLines.join('\n') }
}

/** Normalizes CRLF/CR to LF, leaving a trailing CR in place: it may be half of a CRLF. */
function normalizeNewlines(text: string): string {
  const trailingCr = text.endsWith('\r') ? '\r' : ''
  return text.slice(0, text.length - trailingCr.length).replace(/\r\n?/g, '\n') + trailingCr
}

/**
 * Incremental Server-Sent Events parser. Feed it decoded text chunks as they
 * arrive; it returns the complete frames found so far and buffers the rest.
 */
export class SseParser {
  private buffer = ''

  push(chunk: string): SseFrame[] {
    this.buffer = normalizeNewlines(this.buffer + chunk)
    const parts = this.buffer.split('\n\n')
    this.buffer = parts.pop() ?? ''
    return parts.flatMap((part) => {
      const frame = parseFrame(part)
      return frame ? [frame] : []
    })
  }

  flush(): SseFrame[] {
    const frame = parseFrame(this.buffer)
    this.buffer = ''
    return frame ? [frame] : []
  }
}
