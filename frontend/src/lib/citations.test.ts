import { describe, expect, it } from 'vitest'
import { formatLocation, splitCitations } from './citations'
import { source1 } from '@/test/fixtures'

const sources = [source1, { ...source1, n: 2 }]

describe('splitCitations', () => {
  it('splits text around known markers', () => {
    expect(splitCitations('See [1] and [2].', sources)).toEqual([
      { kind: 'text', text: 'See ' },
      { kind: 'citation', n: 1 },
      { kind: 'text', text: ' and ' },
      { kind: 'citation', n: 2 },
      { kind: 'text', text: '.' },
    ])
  })

  it('removes markers without a matching source', () => {
    expect(splitCitations('Array a[5] and [1] [9].', [source1])).toEqual([
      { kind: 'text', text: 'Array a and ' },
      { kind: 'citation', n: 1 },
      { kind: 'text', text: '.' },
    ])
  })

  it('splits groups into separate citations', () => {
    expect(splitCitations('Both [1, 2] and [1,2].', sources)).toEqual([
      { kind: 'text', text: 'Both ' },
      { kind: 'citation', n: 1 },
      { kind: 'citation', n: 2 },
      { kind: 'text', text: ' and ' },
      { kind: 'citation', n: 1 },
      { kind: 'citation', n: 2 },
      { kind: 'text', text: '.' },
    ])
  })

  it('drops unknown numbers inside a group', () => {
    expect(splitCitations('Fact [1, 9].', [source1])).toEqual([
      { kind: 'text', text: 'Fact ' },
      { kind: 'citation', n: 1 },
      { kind: 'text', text: '.' },
    ])
  })

  it('removes every marker when there are no sources', () => {
    expect(splitCitations('x [1] y [2, 3]', [])).toEqual([{ kind: 'text', text: 'x y' }])
  })

  it('hides an unfinished trailing marker only while streaming', () => {
    expect(splitCitations('Done [', sources, true)).toEqual([{ kind: 'text', text: 'Done' }])
    expect(splitCitations('Done [1', sources, true)).toEqual([{ kind: 'text', text: 'Done' }])
    expect(splitCitations('Done [1,', sources, true)).toEqual([{ kind: 'text', text: 'Done' }])
    expect(splitCitations('Done [', sources)).toEqual([{ kind: 'text', text: 'Done [' }])
  })

  it('keeps the strict marker grammar: whitespace only around commas', () => {
    expect(splitCitations('Keep [ 1 ] and [1 ,2 ] as is.', sources)).toEqual([
      { kind: 'text', text: 'Keep [ 1 ] and [1 ,2 ] as is.' },
    ])
    expect(splitCitations('Both [1 , 2] and [1,2].', sources)).toEqual([
      { kind: 'text', text: 'Both ' },
      { kind: 'citation', n: 1 },
      { kind: 'citation', n: 2 },
      { kind: 'text', text: ' and ' },
      { kind: 'citation', n: 1 },
      { kind: 'citation', n: 2 },
      { kind: 'text', text: '.' },
    ])
  })

  it('hides a partial marker in linear time after long whitespace runs', () => {
    const text = `${' '.repeat(50_000)}text [1`
    const started = performance.now()
    const result = splitCitations(text, sources, true)
    expect(performance.now() - started).toBeLessThan(50)
    expect(result).toEqual([{ kind: 'text', text: `${' '.repeat(50_000)}text` }])
  })
})

describe('formatLocation', () => {
  it('formats ranges and single lines', () => {
    expect(formatLocation(source1)).toBe('app/api/users.py:10-40')
    expect(formatLocation({ ...source1, end_line: 10 })).toBe('app/api/users.py:10')
  })
})
