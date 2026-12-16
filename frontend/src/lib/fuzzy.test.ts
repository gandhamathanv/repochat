import { describe, expect, it } from 'vitest'
import { fuzzyFilter, fuzzyRank, type FuzzyCandidate } from './fuzzy'

const file = (path: string, chunkCount = 1): FuzzyCandidate => ({ path, kind: 'file', chunkCount })
const folder = (path: string, chunkCount = 1): FuzzyCandidate => ({
  path,
  kind: 'folder',
  chunkCount,
})

describe('fuzzyFilter', () => {
  it('with an empty query lists top-level folders first, then the most-chunked files', () => {
    const items = [
      file('small.py', 1),
      file('api/big.py', 9),
      folder('api/models', 3),
      folder('api', 10),
      folder('docs', 2),
      file('mid.py', 4),
      file('last.py', 0),
    ]
    expect(fuzzyFilter(items, '').map((m) => m.item.path)).toEqual([
      'api',
      'docs',
      'api/big.py',
      'mid.py',
      'small.py',
    ])
    expect(fuzzyFilter(items, '  ')).toHaveLength(5)
  })

  it('matches subsequences case-insensitively and reports matched indices', () => {
    const [match] = fuzzyFilter([file('api/Tokens.py')], 'atk')
    expect(match?.indices).toEqual([0, 4, 6])
  })

  it('drops items that do not contain the query as a subsequence', () => {
    expect(fuzzyFilter([file('api/users.py')], 'tok')).toEqual([])
    expect(fuzzyFilter([file('ab')], 'ba')).toEqual([])
  })

  it('prefers a basename match over a scattered path match', () => {
    const items = [file('state/foo/task_ops_k.py'), file('api/tokens.py')]
    expect(fuzzyFilter(items, 'tok').map((m) => m.item.path)).toEqual([
      'api/tokens.py',
      'state/foo/task_ops_k.py',
    ])
  })

  it('rewards consecutive characters and segment starts', () => {
    const items = [file('src/xaxbxc.ts'), file('src/abc.ts'), file('src/a_b_c.ts')]
    const ranked = fuzzyFilter(items, 'abc').map((m) => m.item.path)
    expect(ranked[0]).toBe('src/abc.ts')
    expect(ranked[1]).toBe('src/a_b_c.ts')
  })

  it('breaks ties with the shorter path', () => {
    const items = [file('a/long/dir/tokens.py'), file('api/tokens.py')]
    expect(fuzzyFilter(items, 'tokens').map((m) => m.item.path)[0]).toBe('api/tokens.py')
  })

  it('matches across path separators and returns folders too', () => {
    const items = [folder('api/models'), file('api/models/user.py'), file('web/app.ts')]
    const paths = fuzzyFilter(items, 'api/mod').map((m) => m.item.path)
    expect(paths).toEqual(['api/models', 'api/models/user.py'])
  })

  it('caps the result at the limit', () => {
    const items = Array.from({ length: 20 }, (_, i) => file(`src/f${i}.ts`))
    expect(fuzzyFilter(items, 'f')).toHaveLength(5)
    expect(fuzzyFilter(items, 'f', 2)).toHaveLength(2)
  })
})

describe('fuzzyRank', () => {
  it('returns every match in the same order fuzzyFilter slices', () => {
    const items = Array.from({ length: 12 }, (_, i) => file(`src/file${i}.py`))
    const all = fuzzyRank(items, 'file')
    expect(all).toHaveLength(12)
    expect(fuzzyFilter(items, 'file')).toEqual(all.slice(0, 5))
    expect(fuzzyRank(items, '')).toHaveLength(12)
  })
})
