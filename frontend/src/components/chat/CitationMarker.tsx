import { HoverCard, HoverCardContent, HoverCardTrigger } from '@/components/ui/hover-card'
import { formatLocation } from '@/lib/citations'
import type { Source } from '@/types/api'

interface CitationMarkerProps {
  source: Source
  onOpen: (source: Source) => void
}

/** Inline `[n]` chip: hover previews path:lines + symbol, click opens the source panel. */
export function CitationMarker({ source, onOpen }: CitationMarkerProps) {
  return (
    <HoverCard>
      <HoverCardTrigger
        render={<button type="button" />}
        onClick={() => onOpen(source)}
        aria-label={`Source ${source.n}: ${formatLocation(source)}`}
        className="mx-0.5 inline-flex h-4 min-w-4 -translate-y-px items-center justify-center rounded-full bg-field px-1 align-middle text-[0.65rem] font-medium text-ink shadow-hairline outline-none hover:bg-brand-tint hover:text-brand-ink focus-visible:ring-2 focus-visible:ring-ring"
      >
        {source.n}
      </HoverCardTrigger>
      <HoverCardContent className="w-72">
        <p className="font-mono text-xs break-all">{formatLocation(source)}</p>
        {source.symbol && <p className="mt-1 text-xs text-muted-foreground">{source.symbol}</p>}
      </HoverCardContent>
    </HoverCard>
  )
}
