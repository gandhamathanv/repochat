// @vitest-environment jsdom
import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { makeRepo } from '@/test/fixtures'
import { useIngestStatus } from './useIngestStatus'

beforeEach(() => vi.useFakeTimers())
afterEach(() => vi.useRealTimers())

describe('useIngestStatus', () => {
  it('polls active repos each interval and stops once none are active', async () => {
    const fetchRepo = vi
      .fn()
      .mockResolvedValueOnce(makeRepo({ status: 'embedding', progress: 0.5 }))
      .mockResolvedValue(makeRepo({ status: 'ready', progress: 1 }))
    const updates: string[] = []
    const onUpdate = vi.fn((repo: { status: string }) => updates.push(repo.status))
    let repos = [makeRepo({ status: 'queued', progress: 0 })]

    const { rerender } = renderHook(() => useIngestStatus(repos, onUpdate, fetchRepo, 1500))

    await act(() => vi.advanceTimersByTimeAsync(1500))
    expect(fetchRepo).toHaveBeenCalledTimes(1)
    expect(updates).toEqual(['embedding'])

    await act(() => vi.advanceTimersByTimeAsync(1500))
    expect(updates).toEqual(['embedding', 'ready'])
    repos = [makeRepo({ status: 'ready' })]
    rerender()

    await act(() => vi.advanceTimersByTimeAsync(10_000))
    expect(fetchRepo).toHaveBeenCalledTimes(2)
  })

  it('never polls repos that are already ready or failed', async () => {
    const fetchRepo = vi.fn()
    const repos = [
      makeRepo({ status: 'ready' }),
      makeRepo({ id: 'b', status: 'failed', error: 'x' }),
    ]
    renderHook(() => useIngestStatus(repos, vi.fn(), fetchRepo, 1500))
    await act(() => vi.advanceTimersByTimeAsync(10_000))
    expect(fetchRepo).not.toHaveBeenCalled()
  })

  it('reports a poll error and keeps polling', async () => {
    const fetchRepo = vi
      .fn()
      .mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValue(makeRepo({ status: 'parsing' }))
    const repos = [makeRepo({ status: 'queued' })]
    const { result } = renderHook(() => useIngestStatus(repos, vi.fn(), fetchRepo, 1500))
    await act(() => vi.advanceTimersByTimeAsync(1500))
    expect(result.current.error).toBe('offline')
    await act(() => vi.advanceTimersByTimeAsync(1500))
    expect(result.current.error).toBeNull()
  })
})
