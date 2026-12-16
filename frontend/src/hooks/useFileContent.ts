import { useEffect, useState } from 'react'
import { getFileContent } from '@/api/client'
import { ApiError } from '@/api/errors'
import type { FileContent } from '@/types/api'

type FetchContent = (repoId: string, path: string) => Promise<FileContent>

export const REINDEX_MESSAGE = 'Re-index this repository to view its files.'

interface Failure {
  key: string
  message: string
}

function failureMessage(caught: unknown): string {
  if (caught instanceof ApiError && caught.status === 404) return REINDEX_MESSAGE
  return caught instanceof Error ? caught.message : 'Could not load the file.'
}

/**
 * Content of one opened file. Successful loads are cached per (repo, path) for the session so
 * reopening a file is instant; failures are not cached, so reopening retries. A 404 means the
 * repo was indexed before file contents were stored, which a re-index fixes.
 */
export function useFileContent(
  repoId: string | null,
  path: string | null,
  fetchContent: FetchContent = getFileContent,
) {
  const [cache, setCache] = useState<Record<string, FileContent>>({})
  const [failure, setFailure] = useState<Failure | null>(null)
  const key = repoId && path ? `${repoId}\u0000${path}` : null
  const cached = key ? cache[key] : undefined

  useEffect(() => {
    if (!repoId || !path || !key || cached) return
    let cancelled = false
    fetchContent(repoId, path)
      .then((file) => {
        if (cancelled) return
        setCache((current) => ({ ...current, [key]: file }))
        setFailure(null)
      })
      .catch((caught: unknown) => {
        if (!cancelled) setFailure({ key, message: failureMessage(caught) })
      })
    return () => {
      cancelled = true
    }
  }, [repoId, path, key, cached, fetchContent])

  const error = key && !cached && failure?.key === key ? failure.message : null
  return { file: cached ?? null, loading: key !== null && !cached && error === null, error }
}
