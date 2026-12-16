import { useEffect, useRef } from 'react'
import { File, Folder } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { FuzzyMatch } from '@/lib/fuzzy'
import { optionId, type MentionCandidate } from '@/lib/mentions'

interface MentionPopoverProps {
  id: string
  matches: readonly FuzzyMatch<MentionCandidate>[]
  activeIndex: number
  onSelect: (match: FuzzyMatch<MentionCandidate>) => void
  onHover: (index: number) => void
  /** More matches exist beyond `matches`. */
  hasMore: boolean
  onLoadMore: () => void
}

const SCROLL_BOTTOM_TOLERANCE_PX = 4

/** Characters of `path` split into runs, so matched ones can be emphasised. */
function highlight(path: string, indices: readonly number[]): { text: string; hit: boolean }[] {
  const hits = new Set(indices)
  const runs: { text: string; hit: boolean }[] = []
  for (let index = 0; index < path.length; index++) {
    const hit = hits.has(index)
    const last = runs[runs.length - 1]
    if (last && last.hit === hit) last.text += path[index]
    else runs.push({ text: path[index] ?? '', hit })
  }
  return runs
}

export function MentionPopover({
  id,
  matches,
  activeIndex,
  onSelect,
  onHover,
  hasMore,
  onLoadMore,
}: MentionPopoverProps) {
  const list = useRef<HTMLUListElement>(null)

  useEffect(() => {
    const option = list.current?.querySelector('[aria-selected="true"]')
    // jsdom has no scrollIntoView
    if (option && typeof option.scrollIntoView === 'function') {
      option.scrollIntoView({ block: 'nearest' })
    }
  }, [activeIndex, matches.length])

  return (
    <ul
      ref={list}
      id={id}
      role="listbox"
      aria-label="Files and folders"
      onScroll={(event) => {
        const el = event.currentTarget
        if (el.scrollHeight - el.scrollTop - el.clientHeight <= SCROLL_BOTTOM_TOLERANCE_PX)
          onLoadMore()
      }}
      className="absolute inset-x-4 bottom-full z-20 mb-2 max-h-60 overflow-y-auto rounded-2xl bg-surface p-1 text-ink shadow-overlay"
    >
      {matches.map((match, index) => {
        const Icon = match.item.kind === 'folder' ? Folder : File
        const selected = index === activeIndex
        return (
          <li
            key={`${match.item.kind}:${match.item.path}`}
            id={optionId(id, index)}
            role="option"
            aria-selected={selected}
            onMouseDown={(event) => {
              event.preventDefault()
              onSelect(match)
            }}
            onMouseMove={() => onHover(index)}
            className={cn(
              'flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 text-sm',
              selected && 'bg-hover text-ink',
            )}
          >
            <Icon className="size-4 shrink-0 text-ink-3" aria-hidden />
            <span className="sr-only">{match.item.kind === 'folder' ? 'Folder' : 'File'}</span>
            <span className="min-w-0 truncate font-mono text-xs text-ink-2">
              {highlight(match.item.path, match.indices).map((run, position) => (
                <span key={position} className={cn(run.hit && 'font-semibold text-ink')}>
                  {run.text}
                </span>
              ))}
            </span>
          </li>
        )
      })}
      {hasMore && (
        <li
          role="presentation"
          onMouseDown={(event) => {
            event.preventDefault()
            onLoadMore()
          }}
          className="cursor-pointer px-2 py-1.5 text-xs text-ink-3"
        >
          ↓ more…
        </li>
      )}
      <li
        role="presentation"
        className="sticky bottom-0 -mx-1 -mb-1 mt-1 border-t border-line bg-surface px-3 py-2 text-xs text-ink-3"
      >
        Type to search files
      </li>
    </ul>
  )
}
