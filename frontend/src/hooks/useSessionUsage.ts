import { useEffect, useMemo, useState } from 'react'
import { getUsage } from '@/api/client'
import { sumUsage, tokensByModel } from '@/lib/usage'
import type { UsageReport, UsageSummary, UsageTotal } from '@/types/api'

export interface SessionUsage {
  total: UsageTotal
  byModel: Record<string, number>
  /** Server-side totals for the repo (all sessions); null until loaded or if unavailable. */
  report: UsageReport | null
}

type FetchUsage = (repoId: string) => Promise<UsageReport>

/** Sums usage across the conversation and loads the repo's recorded totals. */
export function useSessionUsage(
  repoId: string | null,
  usages: readonly (UsageSummary | null)[],
  fetchUsage: FetchUsage = getUsage,
): SessionUsage {
  const [loaded, setLoaded] = useState<{ repoId: string; report: UsageReport } | null>(null)

  useEffect(() => {
    if (!repoId) return
    let cancelled = false
    fetchUsage(repoId)
      .then((report) => {
        if (!cancelled) setLoaded({ repoId, report })
      })
      .catch(() => {
        // The repo-wide report is supplementary; the session total still works without it.
        if (!cancelled) setLoaded(null)
      })
    return () => {
      cancelled = true
    }
  }, [repoId, fetchUsage])

  return useMemo(
    () => ({
      total: sumUsage(usages),
      byModel: tokensByModel(usages),
      report: loaded && loaded.repoId === repoId ? loaded.report : null,
    }),
    [usages, loaded, repoId],
  )
}
