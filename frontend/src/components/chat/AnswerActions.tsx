/* Adapted from Beautiful UI (https://www.beautifului.dev), Copyright (c) 2026 Shane Levine, MIT License. */
import { Check, Copy, RotateCw } from 'lucide-react'
import type { ReactNode } from 'react'
import { Monogram } from '@/components/bui/EntityChip'
import { useCopyToClipboard } from '@/hooks/use-copy-to-clipboard'
import { fileTypeLabel } from '@/lib/fileType'
import type { Source } from '@/types/api'
import { COLLAPSED_SOURCE_COUNT } from './SourceCards'

const STACKED_BADGES = 3

interface AnswerActionsProps {
  /** Answer text copied by the copy button; the button is hidden while empty. */
  content: string
  sources: readonly Source[]
  sourcesExpanded: boolean
  onToggleSources: () => void
  /** Null hides the regenerate button. */
  onRegenerate: (() => void) | null
  /** Usage pill slot. */
  children: ReactNode
}

const ICON_BUTTON =
  'inline-flex size-7 items-center justify-center rounded-control text-ink-2 outline-none hover:bg-hover hover:text-ink focus-visible:ring-2 focus-visible:ring-ring'

/** Row under an answer: copy, regenerate, a stacked sources summary, and the usage pill. */
export function AnswerActions({
  content,
  sources,
  sourcesExpanded,
  onToggleSources,
  onRegenerate,
  children,
}: AnswerActionsProps) {
  const { isCopied, copyToClipboard } = useCopyToClipboard()
  const types = [...new Set(sources.map((source) => fileTypeLabel(source.path)))]
  const noun = sources.length === 1 ? 'source' : 'sources'
  const summary = (
    <>
      <span aria-hidden className="flex -space-x-1">
        {types.slice(0, STACKED_BADGES).map((type) => (
          <Monogram key={type} className="ring-2 ring-page">
            {type}
          </Monogram>
        ))}
      </span>
      {sources.length} {noun}
    </>
  )

  return (
    <div className="flex flex-wrap items-center gap-1">
      {content !== '' && (
        <button
          type="button"
          onClick={() => copyToClipboard(content)}
          aria-label={isCopied ? 'Copied' : 'Copy answer'}
          className={ICON_BUTTON}
        >
          {isCopied ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
        </button>
      )}
      {onRegenerate && (
        <button
          type="button"
          onClick={onRegenerate}
          aria-label="Regenerate answer"
          className={ICON_BUTTON}
        >
          <RotateCw className="size-3.5" />
        </button>
      )}
      {sources.length > COLLAPSED_SOURCE_COUNT ? (
        <button
          type="button"
          aria-expanded={sourcesExpanded}
          onClick={onToggleSources}
          className="inline-flex h-7 items-center gap-1.5 rounded-control px-2 text-[12.5px] font-medium text-ink-2 outline-none hover:bg-hover hover:text-ink focus-visible:ring-2 focus-visible:ring-ring"
        >
          {summary}
        </button>
      ) : (
        sources.length > 0 && (
          <span className="inline-flex h-7 items-center gap-1.5 px-2 text-[12.5px] font-medium text-ink-2">
            {summary}
          </span>
        )
      )}
      <span className="ml-1">{children}</span>
    </div>
  )
}
