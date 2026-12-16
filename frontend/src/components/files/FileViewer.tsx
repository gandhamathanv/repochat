import { useEffect, useMemo, useRef, useState } from 'react'
import { AtSign, ExternalLink, X } from 'lucide-react'
import { CODE_BODY, CODE_LINE_TEXT, CodeBlock } from '@/components/bui/CodeBlock'
import { Button } from '@/components/ui/button'
import { githubRangeUrl, lineHighlight, type HighlightRange } from '@/lib/highlights'
import { cn } from '@/lib/utils'
import type { FileContent } from '@/types/api'

interface FileViewerProps {
  /** Path of the file being opened; shown in the header while it loads or fails. */
  path: string
  file: FileContent | null
  loading: boolean
  error: string | null
  onClose: () => void
  onAsk: (path: string) => void
  /** Cited ranges of this file (from one answer), highlighted in the text. */
  highlights?: readonly HighlightRange[]
  /** Citation number whose range is emphasised and scrolled into view first. */
  focusN?: number
}

/** Lines of a file, without the empty line a trailing newline leaves behind. */
function splitLines(content: string): string[] {
  const lines = content.split('\n')
  if (lines[lines.length - 1] === '') lines.pop()
  return lines
}

const NO_HIGHLIGHTS: readonly HighlightRange[] = []

export function FileViewer({
  path,
  file,
  loading,
  error,
  onClose,
  onAsk,
  highlights = NO_HIGHLIGHTS,
  focusN: initialFocusN,
}: FileViewerProps) {
  const [focusN, setFocusN] = useState(initialFocusN)
  const code = useRef<HTMLElement>(null)
  const lines = useMemo(() => (file ? splitLines(file.content) : []), [file])
  const marks = useMemo(
    () => lines.map((_, index) => lineHighlight(index + 1, highlights, focusN)),
    [lines, highlights, focusN],
  )
  const focusedRange = highlights.find((range) => range.n === focusN)
  const focusedStart = focusedRange?.start_line

  useEffect(() => {
    const target = code.current?.querySelector('[data-focus-start]')
    if (target && typeof target.scrollIntoView === 'function') {
      target.scrollIntoView({ block: 'start' })
    }
  }, [focusedStart, file])

  const githubUrl =
    file?.url && focusedRange
      ? githubRangeUrl(file.url, focusedRange.start_line, focusedRange.end_line)
      : (file?.url ?? null)
  return (
    <aside aria-label="File" className="flex h-full w-full flex-col bg-background">
      <CodeBlock
        filename={path}
        meta={
          file &&
          `${file.line_count} ${file.line_count === 1 ? 'line' : 'lines'}${file.language ? ` · ${file.language}` : ''}`
        }
        copyText={file ? file.content : null}
        codeLabel={path}
        actions={
          <Button variant="ghost" size="icon-sm" onClick={onClose} aria-label="Close file viewer">
            <X />
          </Button>
        }
        toolbar={
          highlights.length > 0 && (
            <nav aria-label="References in this file" className="border-b border-line px-3 py-2">
              <p className="mb-1.5 text-xs font-medium text-ink-2">References in this file</p>
              <ul className="flex flex-wrap gap-1.5">
                {highlights.map((range) => (
                  <li key={range.n}>
                    <Button
                      variant={range.n === focusN ? 'default' : 'outline'}
                      size="xs"
                      aria-pressed={range.n === focusN}
                      className="font-mono"
                      onClick={() => setFocusN(range.n)}
                    >
                      [{range.n}] {range.start_line}–{range.end_line}
                    </Button>
                  </li>
                ))}
              </ul>
            </nav>
          )
        }
        status={
          loading || error || !file ? (
            <div className="min-h-0 flex-1">
              {loading && <p className="p-3 text-sm text-ink-2">Loading…</p>}
              {error && (
                <p role="alert" className="p-3 text-sm text-red-ink">
                  {error}
                </p>
              )}
            </div>
          ) : undefined
        }
      >
        <code ref={code} className={CODE_BODY}>
          {lines.map((line, index) => {
            const { highlighted, focused } = marks[index]
            const starting = highlights.filter((range) => range.start_line === index + 1)
            const focusStart = starting.some((range) => range.n === focusN)
            return (
              <span
                key={index}
                data-highlight={highlighted || undefined}
                data-focus={focused || undefined}
                data-focus-start={focusStart || undefined}
                className={cn(
                  'flex border-l-2 border-transparent',
                  highlighted && 'bg-hover',
                  focused && 'border-brand bg-brand-tint',
                )}
              >
                <span className="flex w-14 shrink-0 items-start justify-end gap-1 border-r border-line pr-3 select-none">
                  {starting.map((range) => (
                    <span
                      key={range.n}
                      data-testid="range-badge"
                      className="rounded-full border border-line-strong bg-surface px-1 text-[0.65rem] leading-4 font-medium text-ink"
                    >
                      {range.n}
                    </span>
                  ))}
                  <span data-testid="line-number" className="text-ink-3">
                    {index + 1}
                  </span>
                </span>
                <span className={CODE_LINE_TEXT}>{line}</span>
              </span>
            )
          })}
        </code>
      </CodeBlock>
      <footer className="flex items-center justify-between gap-2 border-t border-line p-3">
        <Button variant="outline" size="sm" onClick={() => onAsk(path)} disabled={!file}>
          <AtSign /> Ask about this file
        </Button>
        {githubUrl && (
          <a
            href={githubUrl}
            target="_blank"
            rel="noreferrer noopener"
            className="inline-flex items-center gap-1 text-sm text-brand-ink underline-offset-4 hover:underline"
          >
            View on GitHub <ExternalLink className="size-3.5" aria-hidden="true" />
          </a>
        )}
      </footer>
    </aside>
  )
}
