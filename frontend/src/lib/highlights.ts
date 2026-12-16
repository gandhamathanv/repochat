import type { Source } from '@/types/api'

/** A cited line range of one answer; `n` is the citation number shown to the user. */
export interface HighlightRange {
  n: number
  start_line: number
  end_line: number
}

export interface LineHighlight {
  highlighted: boolean
  focused: boolean
}

/** Ranges of the answer's sources that cite the same file as `clicked`, in file order. */
export function sameFileHighlights(
  clicked: Pick<Source, 'path'>,
  turnSources: readonly Source[],
): HighlightRange[] {
  return turnSources
    .filter((source) => source.path === clicked.path)
    .map(({ n, start_line, end_line }) => ({ n, start_line, end_line }))
    .sort((a, b) => a.start_line - b.start_line || a.n - b.n)
}

/** Whether a 1-based line sits in any range, and in the focused one (which wins on overlap). */
export function lineHighlight(
  line: number,
  ranges: readonly HighlightRange[],
  focusN: number | undefined,
): LineHighlight {
  let highlighted = false
  let focused = false
  for (const range of ranges) {
    if (line < range.start_line || line > range.end_line) continue
    highlighted = true
    if (range.n === focusN) focused = true
  }
  return { highlighted, focused }
}

/** GitHub blob URL pointing at a line range, replacing any existing fragment. */
export function githubRangeUrl(url: string, start: number, end: number): string {
  const base = url.split('#')[0]
  return start === end ? `${base}#L${start}` : `${base}#L${start}-L${end}`
}
