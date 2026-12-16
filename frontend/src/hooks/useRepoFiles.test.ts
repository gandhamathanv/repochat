// @vitest-environment jsdom
import { renderHook, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { RepoFile } from '@/types/api'
import { useRepoFiles } from './useRepoFiles'

const files: RepoFile[] = [{ path: 'api/tokens.py', language: 'python', chunk_count: 3 }]

describe('useRepoFiles', () => {
  it('fetches once per ready repo, derives folders and caches', async () => {
    const fetchFiles = vi.fn().mockResolvedValue(files)
    const { result, rerender } = renderHook(
      ({ id, ready }) => useRepoFiles(id, ready, fetchFiles),
      { initialProps: { id: 'r1' as string | null, ready: true } },
    )
    await waitFor(() => expect(result.current.map((c) => c.path)).toEqual(['api', 'api/tokens.py']))
    rerender({ id: 'r2', ready: true })
    rerender({ id: 'r1', ready: true })
    expect(result.current).toHaveLength(2)
    expect(fetchFiles.mock.calls.map(([id]) => id)).toEqual(['r1', 'r2'])
  })

  it('does not fetch until the repo is ready', () => {
    const fetchFiles = vi.fn().mockResolvedValue(files)
    const { result } = renderHook(() => useRepoFiles('r1', false, fetchFiles))
    expect(fetchFiles).not.toHaveBeenCalled()
    expect(result.current).toEqual([])
  })

  it('stays empty when the request fails', async () => {
    const fetchFiles = vi.fn().mockRejectedValue(new Error('boom'))
    const { result } = renderHook(() => useRepoFiles('r1', true, fetchFiles))
    await waitFor(() => expect(fetchFiles).toHaveBeenCalled())
    expect(result.current).toEqual([])
  })
})
