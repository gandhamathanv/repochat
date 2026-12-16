import { describe, expect, it } from 'vitest'
import type { Source } from '@/types/api'
import { githubRangeUrl, lineHighlight, sameFileHighlights } from './highlights'

const src = (n: number, path: string, start: number, end: number): Source => ({
  n,
  path,
  start_line: start,
  end_line: end,
  symbol: null,
  language: null,
  kind: 'code',
  snippet: '',
  url: null,
})

describe('sameFileHighlights', () => {
  it('keeps only sources of the clicked path, sorted by start line', () => {
    const sources = [src(1, 'a.py', 50, 60), src(2, 'b.py', 1, 5), src(3, 'a.py', 10, 20)]
    expect(sameFileHighlights(sources[0], sources)).toEqual([
      { n: 3, start_line: 10, end_line: 20 },
      { n: 1, start_line: 50, end_line: 60 },
    ])
  })
})

describe('lineHighlight', () => {
  const ranges = [
    { n: 1, start_line: 10, end_line: 20 },
    { n: 2, start_line: 15, end_line: 30 },
  ]

  it('is neither highlighted nor focused outside every range', () => {
    expect(lineHighlight(9, ranges, 1)).toEqual({ highlighted: false, focused: false })
    expect(lineHighlight(31, ranges, 1)).toEqual({ highlighted: false, focused: false })
  })

  it('highlights range bounds inclusively', () => {
    expect(lineHighlight(10, ranges, 2)).toEqual({ highlighted: true, focused: false })
    expect(lineHighlight(30, ranges, 1)).toEqual({ highlighted: true, focused: false })
  })

  it('lets the focused range win where ranges overlap', () => {
    expect(lineHighlight(17, ranges, 2)).toEqual({ highlighted: true, focused: true })
    expect(lineHighlight(17, ranges, 1)).toEqual({ highlighted: true, focused: true })
    expect(lineHighlight(17, ranges, undefined)).toEqual({ highlighted: true, focused: false })
  })
})

describe('githubRangeUrl', () => {
  it('appends a line range and replaces an existing fragment', () => {
    expect(githubRangeUrl('https://github.com/o/r/blob/abc/a.py', 130, 148)).toBe(
      'https://github.com/o/r/blob/abc/a.py#L130-L148',
    )
    expect(githubRangeUrl('https://github.com/o/r/blob/abc/a.py#L1-L2', 5, 5)).toBe(
      'https://github.com/o/r/blob/abc/a.py#L5',
    )
  })
})
