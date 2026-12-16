import { ChevronRight } from 'lucide-react'
import { useState } from 'react'
import { Monogram } from '@/components/bui/EntityChip'
import { formatLocation } from '@/lib/citations'
import { fileTypeLabel } from '@/lib/fileType'
import type { Source } from '@/types/api'

export const COLLAPSED_SOURCE_COUNT = 3

interface SourceCardsProps {
  sources: readonly Source[]
  expanded: boolean
  onToggleExpanded: () => void
  onOpen: (source: Source) => void
}

/** Retrieved chunks as compact rows; the chevron reveals the snippet, the path opens the file. */
export function SourceCards({ sources, expanded, onToggleExpanded, onOpen }: SourceCardsProps) {
  const [snippetsOpen, setSnippetsOpen] = useState<ReadonlySet<number>>(new Set())
  const toggleSnippet = (n: number) =>
    setSnippetsOpen((current) => {
      const next = new Set(current)
      if (!next.delete(n)) next.add(n)
      return next
    })
  if (sources.length === 0) return null
  const collapsible = sources.length > COLLAPSED_SOURCE_COUNT
  const shown = expanded ? sources : sources.slice(0, COLLAPSED_SOURCE_COUNT)

  return (
    <section aria-label="Sources" className="flex flex-col gap-2">
      <div className="flex items-center gap-2 px-0.5">
        <h3 className="text-[13px] font-semibold text-ink">Sources</h3>
        <span className="inline-flex h-5 items-center rounded-md bg-inset px-1.5 text-[11.5px] font-medium text-ink-2 shadow-hairline tabular-nums">
          {sources.length}
        </span>
      </div>
      <ul className="flex flex-col gap-2">
        {shown.map((source, index) => {
          const lines = source.end_line - source.start_line + 1
          const open = snippetsOpen.has(source.n)
          const location = formatLocation(source)
          return (
            <li
              key={source.n}
              className="bui-fade-up overflow-hidden rounded-card bg-surface shadow-card"
              style={{ '--bui-delay': `${index * 60}ms` } as React.CSSProperties}
            >
              <div className="flex items-center gap-1 pr-3 pl-1">
                <button
                  type="button"
                  aria-expanded={open}
                  aria-label={`${open ? 'Hide' : 'Show'} snippet for source ${source.n}`}
                  onClick={() => toggleSnippet(source.n)}
                  className="inline-flex size-7 shrink-0 items-center justify-center rounded-control text-ink-3 outline-none hover:bg-hover hover:text-ink focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <ChevronRight
                    aria-hidden
                    className={`size-3.5 motion-safe:transition-transform ${open ? 'rotate-90' : ''}`}
                  />
                </button>
                <button
                  type="button"
                  aria-label={`Open source ${source.n}: ${location}`}
                  onClick={() => onOpen(source)}
                  className="flex min-w-0 flex-1 items-center gap-1.5 rounded-control py-2 text-left text-[13px] outline-none hover:text-brand-ink focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <span className="text-ink-3 tabular-nums">[{source.n}]</span>
                  <span className="truncate font-mono text-[12.5px] font-medium text-ink">
                    {location}
                  </span>
                  {source.symbol && (
                    <span className="hidden truncate font-mono text-[12px] text-ink-2 sm:inline">
                      {source.symbol}
                    </span>
                  )}
                </button>
                <span className="shrink-0 text-[12px] text-ink-3 tabular-nums">
                  {lines} {lines === 1 ? 'line' : 'lines'}
                </span>
                <Monogram>{fileTypeLabel(source.path)}</Monogram>
              </div>
              {open && (
                <pre className="max-h-60 overflow-auto border-t border-line px-3 py-2 font-mono text-[12px] leading-relaxed text-ink-2">
                  {source.snippet}
                </pre>
              )}
            </li>
          )
        })}
      </ul>
      {collapsible && (
        <button
          type="button"
          onClick={onToggleExpanded}
          className="w-fit rounded-control px-1.5 py-1 text-[12.5px] font-medium text-brand-ink outline-none hover:bg-hover focus-visible:ring-2 focus-visible:ring-ring"
        >
          {expanded ? 'Show fewer' : `Show all ${sources.length}`}
        </button>
      )}
    </section>
  )
}
