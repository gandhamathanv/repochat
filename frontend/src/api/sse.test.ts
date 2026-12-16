import { describe, expect, it } from 'vitest'
import { SseParser } from './sse'

describe('SseParser', () => {
  it('parses a complete frame', () => {
    const frames = new SseParser().push('event: token\ndata: {"text":"hi"}\n\n')
    expect(frames).toEqual([{ event: 'token', data: '{"text":"hi"}' }])
  })

  it('parses multiple frames in one chunk', () => {
    const frames = new SseParser().push(
      'event: token\ndata: {"text":"a"}\n\nevent: token\ndata: {"text":"b"}\n\nevent: done\ndata: {}\n\n',
    )
    expect(frames.map((f) => f.event)).toEqual(['token', 'token', 'done'])
  })

  it('buffers a frame split across chunks', () => {
    const parser = new SseParser()
    expect(parser.push('event: tok')).toEqual([])
    expect(parser.push('en\ndata: {"te')).toEqual([])
    expect(parser.push('xt":"hi"}\n')).toEqual([])
    expect(parser.push('\n')).toEqual([{ event: 'token', data: '{"text":"hi"}' }])
  })

  it('handles a delimiter split between chunks and CRLF line endings', () => {
    const parser = new SseParser()
    expect(parser.push('event: done\r\ndata: {}\r\n\r')).toEqual([])
    expect(parser.push('\n')).toEqual([{ event: 'done', data: '{}' }])
  })

  it('parses an error frame', () => {
    const frames = new SseParser().push(
      'event: error\ndata: {"code":"LLM_TIMEOUT","message":"Timed out"}\n\n',
    )
    expect(frames).toEqual([
      { event: 'error', data: '{"code":"LLM_TIMEOUT","message":"Timed out"}' },
    ])
  })

  it('ignores comments and joins multi-line data', () => {
    const frames = new SseParser().push(': keepalive\n\nevent: x\ndata: a\ndata: b\n\n')
    expect(frames).toEqual([{ event: 'x', data: 'a\nb' }])
  })

  it('flushes a trailing frame without a final blank line', () => {
    const parser = new SseParser()
    parser.push('event: done\ndata: {}')
    expect(parser.flush()).toEqual([{ event: 'done', data: '{}' }])
  })
})
