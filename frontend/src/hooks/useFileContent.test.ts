// @vitest-environment jsdom
import { renderHook, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/api/errors'
import type { FileContent } from '@/types/api'
import { REINDEX_MESSAGE, useFileContent } from './useFileContent'

const file = (path: string): FileContent => ({
  path,
  language: 'python',
  line_count: 1,
  content: 'x = 1\n',
  url: null,
})

describe('useFileContent', () => {
  it('loads a file and caches it per repo and path', async () => {
    const fetchContent = vi.fn((_repo: string, path: string) => Promise.resolve(file(path)))
    const { result, rerender } = renderHook(
      ({ id, path }) => useFileContent(id, path, fetchContent),
      {
        initialProps: { id: 'r1' as string | null, path: 'a.py' as string | null },
      },
    )
    expect(result.current).toEqual({ file: null, loading: true, error: null })
    await waitFor(() => expect(result.current.file?.path).toBe('a.py'))
    expect(result.current.loading).toBe(false)

    rerender({ id: 'r1', path: 'b.py' })
    await waitFor(() => expect(result.current.file?.path).toBe('b.py'))
    rerender({ id: 'r1', path: 'a.py' })
    expect(result.current.file?.path).toBe('a.py')
    rerender({ id: 'r2', path: 'a.py' })
    await waitFor(() => expect(fetchContent).toHaveBeenCalledWith('r2', 'a.py'))
    expect(fetchContent.mock.calls.map(([repo, path]) => `${repo}:${path}`)).toEqual([
      'r1:a.py',
      'r1:b.py',
      'r2:a.py',
    ])
  })

  it('does nothing without a repo and path', () => {
    const fetchContent = vi.fn()
    const { result } = renderHook(() => useFileContent('r1', null, fetchContent))
    expect(fetchContent).not.toHaveBeenCalled()
    expect(result.current).toEqual({ file: null, loading: false, error: null })
  })

  it('maps a 404 to the re-index message', async () => {
    const fetchContent = vi.fn().mockRejectedValue(new ApiError('file_not_found', 'nope', 404))
    const { result } = renderHook(() => useFileContent('r1', 'a.py', fetchContent))
    await waitFor(() => expect(result.current.error).toBe(REINDEX_MESSAGE))
    expect(result.current.loading).toBe(false)
  })

  it('shows other errors and retries them on the next open', async () => {
    const fetchContent = vi
      .fn()
      .mockRejectedValueOnce(new ApiError('network_error', 'Could not reach the server.'))
      .mockResolvedValue(file('a.py'))
    const { result, rerender } = renderHook(
      ({ path }) => useFileContent('r1', path, fetchContent),
      {
        initialProps: { path: 'a.py' },
      },
    )
    await waitFor(() => expect(result.current.error).toBe('Could not reach the server.'))
    rerender({ path: 'b.py' })
    rerender({ path: 'a.py' })
    await waitFor(() => expect(result.current.file?.path).toBe('a.py'))
    expect(result.current.error).toBeNull()
  })
})
