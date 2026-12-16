/** Dependency-free fuzzy matcher for the "@" mention picker (a few thousand paths at most). */

export interface FuzzyCandidate {
  path: string
  kind: 'file' | 'folder'
  chunkCount: number
}

export interface FuzzyMatch<T extends FuzzyCandidate> {
  item: T
  score: number
  /** Positions in `item.path` of the matched characters, ascending. */
  indices: number[]
}

export const DEFAULT_MATCH_LIMIT = 5

const SEGMENT_SEPARATORS = '/_-.'
const BASE_SCORE = 1
const CONSECUTIVE_BONUS = 6
const SEGMENT_START_BONUS = 3
const BASENAME_BONUS = 2
const LENGTH_PENALTY = 0.01

function basenameStart(path: string): number {
  return path.lastIndexOf('/') + 1
}

function isSegmentStart(path: string, index: number): boolean {
  return index === 0 || SEGMENT_SEPARATORS.includes(path[index - 1] ?? '')
}

function scoreIndices(path: string, indices: number[]): number {
  const base = basenameStart(path)
  let score = 0
  let previous = -2
  for (const index of indices) {
    score += BASE_SCORE
    if (index === previous + 1) score += CONSECUTIVE_BONUS
    if (isSegmentStart(path, index)) score += SEGMENT_START_BONUS
    if (index >= base) score += BASENAME_BONUS
    previous = index
  }
  return score - path.length * LENGTH_PENALTY
}

/** Leftmost subsequence match of `query` in `text[from:]`, as indices into `text`. */
function subsequence(text: string, query: string, from: number): number[] | null {
  const indices: number[] = []
  let cursor = from
  for (const char of query) {
    const found = text.indexOf(char, cursor)
    if (found === -1) return null
    indices.push(found)
    cursor = found + 1
  }
  return indices
}

function contiguous(text: string, query: string, from: number): number[] | null {
  const start = text.indexOf(query, from)
  if (start === -1) return null
  return Array.from({ length: query.length }, (_, offset) => start + offset)
}

/** Best of: exact substring, subsequence inside the basename, subsequence over the whole path. */
function bestAlignment(path: string, query: string): { score: number; indices: number[] } | null {
  const text = path.toLowerCase()
  const base = basenameStart(path)
  const alignments = [
    contiguous(text, query, base),
    contiguous(text, query, 0),
    subsequence(text, query, base),
    subsequence(text, query, 0),
  ]
  let best: { score: number; indices: number[] } | null = null
  for (const indices of alignments) {
    if (!indices) continue
    const score = scoreIndices(path, indices)
    if (!best || score > best.score) best = { score, indices }
  }
  return best
}

function byChunksThenPath(a: FuzzyCandidate, b: FuzzyCandidate): number {
  return b.chunkCount - a.chunkCount || a.path.localeCompare(b.path)
}

/** With nothing typed yet: top-level folders first, then the most-chunked files. */
function defaults<T extends FuzzyCandidate>(items: readonly T[]): FuzzyMatch<T>[] {
  const topFolders = items.filter((i) => i.kind === 'folder' && !i.path.includes('/'))
  const files = items.filter((i) => i.kind === 'file')
  return [...topFolders.sort(byChunksThenPath), ...files.sort(byChunksThenPath)].map((item) => ({
    item,
    score: 0,
    indices: [],
  }))
}

/** Every match, best first. Callers that page the list rank once and slice. */
export function fuzzyRank<T extends FuzzyCandidate>(
  items: readonly T[],
  query: string,
): FuzzyMatch<T>[] {
  const needle = query.trim().toLowerCase()
  if (needle === '') return defaults(items)
  const matches: FuzzyMatch<T>[] = []
  for (const item of items) {
    const found = bestAlignment(item.path, needle)
    if (found) matches.push({ item, ...found })
  }
  return matches.sort((a, b) => b.score - a.score || a.item.path.localeCompare(b.item.path))
}

export function fuzzyFilter<T extends FuzzyCandidate>(
  items: readonly T[],
  query: string,
  limit: number = DEFAULT_MATCH_LIMIT,
): FuzzyMatch<T>[] {
  return fuzzyRank(items, query).slice(0, limit)
}
