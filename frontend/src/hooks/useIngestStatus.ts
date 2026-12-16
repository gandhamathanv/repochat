import { useEffect, useRef, useState } from 'react'
import { getRepo } from '@/api/client'
import { POLL_INTERVAL_MS } from '@/lib/config'
import { isRepoActive } from '@/lib/repo'
import type { Repo } from '@/types/api'

type FetchRepo = (id: string) => Promise<Repo>

/**
 * Polls GET /api/repos/{id} for every repo that is still being ingested and
 * reports fresh rows via `onUpdate`. The timer stops once none are active.
 */
export function useIngestStatus(
  repos: readonly Repo[],
  onUpdate: (repo: Repo) => void,
  fetchRepo: FetchRepo = getRepo,
  intervalMs: number = POLL_INTERVAL_MS,
) {
  const [error, setError] = useState<string | null>(null)
  const reposRef = useRef(repos)
  const onUpdateRef = useRef(onUpdate)
  const inFlight = useRef(false)
  const hasActive = repos.some((repo) => isRepoActive(repo.status))

  useEffect(() => {
    reposRef.current = repos
    onUpdateRef.current = onUpdate
  })

  useEffect(() => {
    if (!hasActive) return
    const tick = async () => {
      if (inFlight.current) return
      inFlight.current = true
      try {
        const active = reposRef.current.filter((repo) => isRepoActive(repo.status))
        const fresh = await Promise.all(active.map((repo) => fetchRepo(repo.id)))
        for (const repo of fresh) onUpdateRef.current(repo)
        setError(null)
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : 'Could not refresh ingestion status.')
      } finally {
        inFlight.current = false
      }
    }
    const timer = setInterval(() => void tick(), intervalMs)
    return () => clearInterval(timer)
  }, [hasActive, fetchRepo, intervalMs])

  return { error }
}
