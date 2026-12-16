import { Children, useMemo, type ReactNode } from 'react'
import { Streamdown, defaultComponents, type Components } from 'streamdown'
import { splitCitations } from '@/lib/citations'
import type { Source } from '@/types/api'
import { CitationMarker } from './CitationMarker'

interface MarkdownAnswerProps {
  content: string
  sources: readonly Source[]
  streaming: boolean
  onOpenSource: (source: Source, turnSources: readonly Source[]) => void
}

/** Renders answer markdown; `[n]` markers matching a source become clickable badges. */
export function MarkdownAnswer({ content, sources, streaming, onOpenSource }: MarkdownAnswerProps) {
  const components = useMemo<Components>(() => {
    const bySource = new Map(sources.map((source) => [source.n, source]))
    const withCitations = (children: ReactNode): ReactNode =>
      Children.map(children, (child) => {
        if (typeof child !== 'string') return child
        return splitCitations(child, sources, streaming).map((segment, index) => {
          if (segment.kind === 'text') return segment.text
          const source = bySource.get(segment.n)
          return source ? (
            <CitationMarker
              key={index}
              source={source}
              onOpen={(clicked) => onOpenSource(clicked, sources)}
            />
          ) : null
        })
      })
    return {
      // Model output is untrusted: an <img> would fetch an attacker URL with no click (exfiltration).
      img: ({ alt }) => (alt ? <span data-blocked-image>[image: {alt}]</span> : null),
      p: ({ children, ...props }) => (
        <defaultComponents.p {...props}>{withCitations(children)}</defaultComponents.p>
      ),
      li: ({ children, ...props }) => (
        <defaultComponents.li {...props}>{withCitations(children)}</defaultComponents.li>
      ),
      strong: ({ children, ...props }) => (
        <defaultComponents.strong {...props}>{withCitations(children)}</defaultComponents.strong>
      ),
      td: ({ children, ...props }) => (
        <defaultComponents.td {...props}>{withCitations(children)}</defaultComponents.td>
      ),
      th: ({ children, ...props }) => (
        <defaultComponents.th {...props}>{withCitations(children)}</defaultComponents.th>
      ),
      h1: ({ children, ...props }) => (
        <defaultComponents.h1 {...props}>{withCitations(children)}</defaultComponents.h1>
      ),
      h2: ({ children, ...props }) => (
        <defaultComponents.h2 {...props}>{withCitations(children)}</defaultComponents.h2>
      ),
      h3: ({ children, ...props }) => (
        <defaultComponents.h3 {...props}>{withCitations(children)}</defaultComponents.h3>
      ),
      h4: ({ children, ...props }) => (
        <defaultComponents.h4 {...props}>{withCitations(children)}</defaultComponents.h4>
      ),
    }
  }, [sources, onOpenSource, streaming])

  return (
    <Streamdown
      components={components}
      isAnimating={streaming}
      className="text-sm leading-7 [&_a]:underline [&_a]:underline-offset-4 [&_code:not(pre_code)]:rounded-md [&_code:not(pre_code)]:border [&_code:not(pre_code)]:bg-muted [&_code:not(pre_code)]:px-1.5 [&_code:not(pre_code)]:py-0.5 [&_code]:font-mono [&_code]:text-[0.85em] [&_pre]:rounded-lg [&_pre]:border [&_pre]:bg-muted [&_pre]:font-mono"
    >
      {content}
    </Streamdown>
  )
}
