import { ValuePill } from '@/components/bui/ValuePill'
import { HoverCard, HoverCardContent, HoverCardTrigger } from '@/components/ui/hover-card'
import { formatCompact, formatTokens } from '@/lib/usage'
import type { SessionUsage as SessionUsageData } from '@/hooks/useSessionUsage'

interface SessionUsageProps {
  usage: SessionUsageData
  contextWindow: number
}

/** Compact meter: tokens used this session vs the model context window. */
export function SessionUsage({ usage, contextWindow }: SessionUsageProps) {
  const used = usage.total.total
  if (used === 0) return null
  const percent = Math.min(100, (used / contextWindow) * 100)
  const models = Object.entries(usage.byModel)

  return (
    <HoverCard>
      <HoverCardTrigger
        render={<button type="button" />}
        aria-label={`Session usage: ${formatTokens(used)} of ${formatTokens(contextWindow)} tokens`}
        className="hidden rounded-full outline-none focus-visible:ring-2 focus-visible:ring-ring sm:inline-flex"
      >
        <ValuePill tone="neutral" className="gap-1 py-0.5 font-mono tabular-nums">
          <span
            role="meter"
            aria-valuemin={0}
            aria-valuemax={contextWindow}
            aria-valuenow={used}
            aria-label="Context used"
            className="relative h-1 w-8 overflow-hidden rounded-full bg-inset"
          >
            <span
              className="block h-full bg-brand"
              style={{ width: `${Math.max(percent, used > 0 ? 2 : 0)}%` }}
            />
          </span>
          <span>{formatCompact(used)}</span>
        </ValuePill>
      </HoverCardTrigger>
      <HoverCardContent align="end" className="w-72 text-xs">
        <p className="font-medium">Tokens used this session</p>
        <p className="text-ink-2 tabular-nums">
          ↑ {formatTokens(usage.total.input)} in · ↓ {formatTokens(usage.total.output)} out
        </p>
        {models.length > 0 && (
          <ul className="mt-2 flex flex-col gap-0.5">
            {models.map(([model, tokens]) => (
              <li key={model} className="flex justify-between gap-2">
                <span className="font-mono">{model}</span>
                <span className="tabular-nums">{formatTokens(tokens)}</span>
              </li>
            ))}
          </ul>
        )}
        {usage.report && (
          <p className="mt-2 text-ink-2">
            Recorded for this repo: {formatTokens(usage.report.requests)} requests,{' '}
            {formatTokens(usage.report.total_tokens)} tokens
          </p>
        )}
      </HoverCardContent>
    </HoverCard>
  )
}
