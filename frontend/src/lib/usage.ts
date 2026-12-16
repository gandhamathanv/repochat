import type { UsageStep, UsageSummary, UsageTotal } from '@/types/api'

const CHARS_PER_TOKEN = 4
const nf = new Intl.NumberFormat('en-US')

export const EMPTY_TOTAL: UsageTotal = { input: 0, output: 0, total: 0 }

export function formatTokens(value: number): string {
  return nf.format(Math.round(value))
}

/** Rough output-token estimate for text that is still streaming. */
export function estimateTokens(text: string): number {
  return Math.ceil(text.length / CHARS_PER_TOKEN)
}

/** `↑ 1,842 in · ↓ 312 out · 2,154 total`; `~` prefix marks estimates. */
export function formatUsageLine(total: UsageTotal, approximate: boolean): string {
  const mark = approximate ? '~' : ''
  return `↑ ${mark}${formatTokens(total.input)} in · ↓ ${mark}${formatTokens(total.output)} out · ${mark}${formatTokens(total.total)} total`
}

/** `3339` -> `3.3k`, `1250000` -> `1.3M`; small numbers stay whole. */
export function formatCompact(value: number): string {
  const rounded = Math.round(value)
  if (rounded < 1000) return String(rounded)
  const [divisor, suffix] = rounded >= 1_000_000 ? [1_000_000, 'M'] : [1000, 'k']
  return `${(rounded / divisor).toFixed(1).replace(/\.0$/, '')}${suffix}`
}

/** Live total while streaming: the known input plus the larger of reported and estimated output. */
export function estimateLiveTotal(streamedText: string, known: UsageTotal | null): number {
  const output = known && known.output > 0 ? known.output : estimateTokens(streamedText)
  return (known?.input ?? 0) + output
}

export function addTotals(a: UsageTotal, b: UsageTotal): UsageTotal {
  return { input: a.input + b.input, output: a.output + b.output, total: a.total + b.total }
}

export function sumUsage(usages: readonly (UsageSummary | null)[]): UsageTotal {
  return usages.reduce<UsageTotal>(
    (sum, usage) => (usage ? addTotals(sum, usage.total) : sum),
    EMPTY_TOTAL,
  )
}

export function tokensByModel(usages: readonly (UsageSummary | null)[]): Record<string, number> {
  const totals: Record<string, number> = {}
  for (const usage of usages) {
    for (const step of usage?.steps ?? []) {
      totals[step.model] = (totals[step.model] ?? 0) + step.input_tokens + step.output_tokens
    }
  }
  return totals
}

const OUTCOME_LABEL: Record<string, string> = {
  rate_limited: 'rate-limited',
  cooling: 'cooling down',
  over_budget: 'over budget',
  error: 'failed',
}

/** e.g. "gemini-3.6-flash rate-limited → gemini-3.8-flash"; null when the first model served. */
export function describeFallback(step: UsageStep): string | null {
  const skipped = step.attempts.filter((attempt) => attempt.outcome !== 'ok')
  if (skipped.length === 0) return null
  const served = step.attempts.find((attempt) => attempt.outcome === 'ok')?.model ?? step.model
  const from = skipped.map((a) => `${a.model} ${OUTCOME_LABEL[a.outcome] ?? a.outcome}`).join(', ')
  return `${from} → ${served}`
}
