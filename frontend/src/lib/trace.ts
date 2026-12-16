import type { TimingsMs, UsageSummary } from '@/types/api'

export interface TraceStep {
  id: 'rewrite' | 'retrieve' | 'generate'
  label: string
  detail: string
}

const MS_PER_SECOND = 1000

/** `1900` -> `1.9s`. */
export function formatSeconds(ms: number): string {
  return `${(ms / MS_PER_SECOND).toFixed(1)}s`
}

function withTime(detail: string, ms: number | undefined): string {
  return ms === undefined ? detail : `${detail} · ${formatSeconds(ms)}`
}

/**
 * Builds the visible trace from data the API already sends: the usage steps
 * (a `rewrite` step exists only for follow-up questions), the number of sources
 * retrieved, and the per-stage timings from the `done` event.
 */
export function buildTraceSteps(
  usage: UsageSummary | null,
  timings: TimingsMs,
  sourceCount: number,
  refused = false,
): TraceStep[] {
  const steps: TraceStep[] = []
  const rewrite = usage?.steps.find((step) => step.step === 'rewrite')
  if (rewrite) {
    steps.push({
      id: 'rewrite',
      label: 'Rewrote the follow-up',
      detail: withTime(rewrite.model, timings.rewrite),
    })
  }
  const answer = usage?.steps.find((step) => step.step === 'answer')
  const noAnswer = refused || !answer
  const retrieved =
    noAnswer && (refused || sourceCount === 0)
      ? 'no matching code'
      : `${sourceCount} ${sourceCount === 1 ? 'source' : 'sources'}`
  steps.push({
    id: 'retrieve',
    label: 'Searched the code',
    detail: withTime(retrieved, timings.retrieve),
  })
  if (answer && !refused) {
    steps.push({
      id: 'generate',
      label: 'Wrote the answer',
      detail: withTime(answer.model, timings.generate),
    })
  }
  return steps
}
