import { ExternalLink, X } from 'lucide-react'
import { CODE_BODY, CODE_LINE_TEXT, CodeBlock } from '@/components/bui/CodeBlock'
import { Button } from '@/components/ui/button'
import { formatLocation } from '@/lib/citations'
import type { Source } from '@/types/api'

interface SourcePanelProps {
  source: Source
  onClose: () => void
}

export function SourcePanel({ source, onClose }: SourcePanelProps) {
  const lines = source.snippet.split('\n')
  return (
    <aside aria-label="Source" className="flex h-full w-full flex-col bg-background">
      <CodeBlock
        filename={source.path}
        meta={
          <>
            [{source.n}] lines {source.start_line}-{source.end_line}
            {source.language && ` · ${source.language}`}
            {source.symbol && ` · ${source.symbol}`}
          </>
        }
        copyText={source.snippet}
        codeLabel={formatLocation(source)}
        actions={
          <Button variant="ghost" size="icon-sm" onClick={onClose} aria-label="Close source panel">
            <X />
          </Button>
        }
      >
        <code className={CODE_BODY}>
          {lines.map((line, index) => (
            <span key={index} className="flex">
              <span className="w-12 shrink-0 border-r border-line pr-3 text-right text-ink-3 select-none">
                {source.start_line + index}
              </span>
              <span className={CODE_LINE_TEXT}>{line}</span>
            </span>
          ))}
        </code>
      </CodeBlock>
      {source.url && (
        <footer className="border-t border-line p-3">
          <a
            href={source.url}
            target="_blank"
            rel="noreferrer noopener"
            className="inline-flex items-center gap-1 text-sm text-brand-ink underline-offset-4 hover:underline"
          >
            View on GitHub <ExternalLink className="size-3.5" aria-hidden="true" />
          </a>
        </footer>
      )}
    </aside>
  )
}
