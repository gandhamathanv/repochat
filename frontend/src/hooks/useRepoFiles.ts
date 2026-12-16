import { useEffect, useState } from 'react'
import { listRepoFiles } from '@/api/client'
import { buildCandidates, type MentionCandidate } from '@/lib/mentions'
import type { RepoFile } from '@/types/api'

type FetchFiles = (repoId: string) => Promise<RepoFile[]>

const NO_CANDIDATES: MentionCandidate[] = []

/**
 * Files and folders of a ready repo for the "@" picker. Fetched once per repo and cached for the
 * session; a failed fetch leaves the picker empty (the chat still works) and is retried the next
 * time the repo is selected.
 */
export function useRepoFiles(
  repoId: string | null,
  ready: boolean,
  fetchFiles: FetchFiles = listRepoFiles,
): MentionCandidate[] {
  const [byRepo, setByRepo] = useState<Record<string, MentionCandidate[]>>({})
  const cached = repoId ? byRepo[repoId] : undefined

  useEffect(() => {
    if (!repoId || !ready || cached) return
    let cancelled = false
    fetchFiles(repoId)
      .then((files) => {
        if (!cancelled) setByRepo((current) => ({ ...current, [repoId]: buildCandidates(files) }))
      })
      .catch(() => undefined)
    return () => {
      cancelled = true
    }
  }, [repoId, ready, cached, fetchFiles])

  return ready && cached ? cached : NO_CANDIDATES
}
