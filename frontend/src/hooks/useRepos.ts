import { useCallback, useEffect, useState } from 'react'
import * as api from '@/api/client'
import type { Repo } from '@/types/api'

const STORAGE_KEY = 'repo-chat.selected-repo'

export interface RepoApi {
  listRepos: typeof api.listRepos
  createRepoFromUrl: typeof api.createRepoFromUrl
  uploadRepoZip: typeof api.uploadRepoZip
  deleteRepo: typeof api.deleteRepo
}

function readStoredId(): string | null {
  try {
    return localStorage.getItem(STORAGE_KEY)
  } catch {
    return null
  }
}

function storeId(id: string | null): void {
  try {
    if (id) localStorage.setItem(STORAGE_KEY, id)
    else localStorage.removeItem(STORAGE_KEY)
  } catch {
    // Storage can be unavailable (private mode); selection then lasts for the session only.
  }
}

function errorMessage(caught: unknown): string {
  return caught instanceof Error ? caught.message : 'Something went wrong. Please try again.'
}

export function useRepos(client: RepoApi = api) {
  const [repos, setRepos] = useState<Repo[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(readStoredId)

  const select = useCallback((id: string | null) => {
    setSelectedId(id)
    storeId(id)
  }, [])

  useEffect(() => {
    let cancelled = false
    client
      .listRepos()
      .then((list) => {
        if (cancelled) return
        setRepos(list)
        setSelectedId((current) => {
          const valid = list.some((repo) => repo.id === current)
          const next = valid ? current : (list.find((repo) => repo.status === 'ready')?.id ?? null)
          storeId(next)
          return next
        })
      })
      .catch((caught: unknown) => {
        if (!cancelled) setError(errorMessage(caught))
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [client])

  const replace = useCallback((repo: Repo) => {
    setRepos((current) => current.map((item) => (item.id === repo.id ? repo : item)))
  }, [])

  const added = useCallback(
    (repo: Repo) => {
      setRepos((current) => [repo, ...current.filter((item) => item.id !== repo.id)])
      select(repo.id)
    },
    [select],
  )

  const addByUrl = useCallback(
    async (url: string) => added(await client.createRepoFromUrl(url.trim())),
    [added, client],
  )

  const upload = useCallback(
    async (file: File, name?: string) => added(await client.uploadRepoZip(file, name)),
    [added, client],
  )

  const remove = useCallback(
    async (id: string) => {
      await client.deleteRepo(id)
      const rest = repos.filter((repo) => repo.id !== id)
      setRepos(rest)
      if (selectedId === id) select(rest.find((repo) => repo.status === 'ready')?.id ?? null)
    },
    [client, repos, selectedId, select],
  )

  return { repos, loading, error, selectedId, select, replace, addByUrl, upload, remove }
}
