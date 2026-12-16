import { AlertTriangle } from 'lucide-react'
import { HoverCard, HoverCardContent, HoverCardTrigger } from '@/components/ui/hover-card'
import {
  describeFallback,
  estimateLiveTotal,
  formatCompact,
  formatTokens,
  formatUsageLine,
} from '@/lib/usage'
import type { UsageSummary } from '@/types/api'

interface UsageChipProps {
  usage: UsageSummary | null
  streaming: boolean
  /** Text streamed so far; used for the live output estimate. */
  content: string
}

export function UsageChip({ usage, streaming, content }: UsageChipProps) {
  if (!usage && !streaming) return null
  if (!streaming && usage && usage.total.total === 0) return null
  const line =
    !streaming && usage
      ? `${formatCompact(usage.total.total)} tokens`
      : `~${formatCompact(estimateLiveTotal(content, usage?.total ?? null))} tokens`

  return (
    <HoverCard>
      <HoverCardTrigger
        render={<button type="button" data-testid="usage-chip" />}
        className="inline-flex items-center rounded-full bg-field px-2 py-0.5 text-[11.5px] text-ink-2 shadow-hairline tabular-nums outline-none hover:bg-hover focus-visible:ring-2 focus-visible:ring-ring"
      >
        {line}
      </HoverCardTrigger>
      <HoverCardContent className="w-80" align="start">
        {usage && usage.steps.length > 0 ? (
          <>
            <p className="mb-2 text-xs font-medium tabular-nums">
              {formatUsageLine(usage.total, false)}
            </p>
            <ul className="flex flex-col gap-2 text-xs">
              {usage.steps.map((step, index) => {
                const fallback = describeFallback(step)
                return (
                  <li key={`${step.step}-${index}`}>
                    <p className="font-medium capitalize">
                      {step.step} <span className="font-mono font-normal">{step.model}</span>
                    </p>
                    <p className="text-muted-foreground tabular-nums">
                      {step.estimated ? '~' : ''}
                      {formatTokens(step.input_tokens)} in · {step.estimated ? '~' : ''}
                      {formatTokens(step.output_tokens)} out
                      {step.latency_ms !== null && ` · ${formatTokens(step.latency_ms)} ms`}
                      {step.estimated && ' · estimated'}
                    </p>
                    {fallback && (
                      <p className="flex items-center gap-1 text-orange">
                        <AlertTriangle className="size-3 shrink-0" aria-hidden="true" />
                        {fallback}
                      </p>
                    )}
                  </li>
                )
              })}
            </ul>
          </>
        ) : (
          <p className="text-xs text-muted-foreground">
            Per-step usage appears once the model reports it.
          </p>
        )}
      </HoverCardContent>
    </HoverCard>
  )
}
