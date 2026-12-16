/* Adapted from Beautiful UI Code Block (https://www.beautifului.dev), Copyright (c) 2026 Shane Levine, MIT License. */
import { useState, type ReactNode } from 'react'
import { Check, Code, Copy, WrapText } from 'lucide-react'
import { useCopyToClipboard } from '@/hooks/use-copy-to-clipboard'
import { cn } from '@/lib/utils'

interface CodeBlockProps {
  /** Shown in the header next to the `</>` icon. */
  filename: string
  /** Muted second line under the filename (line count, language, ...). */
  meta?: ReactNode
  /** Text the Copy button puts on the clipboard; the button is hidden when null. */
  copyText: string | null
  /** Extra header controls, e.g. a close button. */
  actions?: ReactNode
  /** Rows between header and code (e.g. a references nav). */
  toolbar?: ReactNode
  /** Accessible name of the code region. */
  codeLabel: string
  children: ReactNode
  /** Content below the code surface (loading / error messages) shown instead of code. */
  status?: ReactNode
  className?: string
}

/** Classes for the text span of a code line; wraps (keeping the gutter aligned) when the block is in wrap mode. */
export const CODE_LINE_TEXT =
  'min-w-0 flex-1 pl-3 whitespace-pre group-data-[wrap=true]/code:break-words group-data-[wrap=true]/code:whitespace-pre-wrap'
/** Classes for the `<code>` wrapper: scrolls sideways unless wrapping. */
export const CODE_BODY = 'block min-w-max group-data-[wrap=true]/code:min-w-0'

const HEADER_BUTTON =
  'inline-flex h-7 shrink-0 items-center gap-1 rounded-control px-2 text-xs text-ink-2 transition-colors hover:bg-hover hover:text-ink focus-visible:ring-2 focus-visible:ring-brand focus-visible:outline-none'

/** Code surface: filename header with Copy, then an inset body with a ruled line-number gutter. */
export function CodeBlock({
  filename,
  meta,
  copyText,
  actions,
  toolbar,
  codeLabel,
  children,
  status,
  className,
}: CodeBlockProps) {
  const { isCopied, copyToClipboard } = useCopyToClipboard()
  const [wrap, setWrap] = useState(false)
  return (
    <div className={cn('flex min-h-0 flex-1 flex-col', className)}>
      <header className="flex items-start gap-2 border-b border-line p-3">
        <span className="mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-control bg-inset text-ink-2 shadow-hairline">
          <Code className="size-3.5" aria-hidden="true" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="font-mono text-sm font-medium break-all text-ink">{filename}</p>
          {meta && <p className="mt-0.5 text-xs text-ink-2">{meta}</p>}
        </div>
        {!status && (
          <button
            type="button"
            onClick={() => setWrap((current) => !current)}
            aria-pressed={wrap}
            className={cn(HEADER_BUTTON, wrap && 'bg-hover text-ink')}
          >
            <WrapText className="size-3.5" aria-hidden="true" />
            Wrap lines
          </button>
        )}
        {copyText !== null && (
          <button
            type="button"
            onClick={() => copyToClipboard(copyText)}
            aria-label={isCopied ? 'Copied' : 'Copy code'}
            className={HEADER_BUTTON}
          >
            {isCopied ? (
              <Check className="size-3.5 text-green" aria-hidden="true" />
            ) : (
              <Copy className="size-3.5" aria-hidden="true" />
            )}
            {isCopied ? 'Copied' : 'Copy'}
          </button>
        )}
        {actions}
      </header>
      {toolbar}
      {status}
      {!status && (
        <pre
          data-wrap={wrap}
          className="group/code m-2 min-h-0 flex-1 overflow-auto rounded-control bg-inset py-2 font-mono text-xs leading-5 shadow-hairline"
          aria-label={codeLabel}
        >
          {children}
        </pre>
      )}
    </div>
  )
}
