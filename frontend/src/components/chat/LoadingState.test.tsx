// @vitest-environment jsdom
import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { formatElapsed } from '@/hooks/useElapsed'
import { LoadingState } from './LoadingState'

beforeEach(() => vi.useFakeTimers())
afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

describe('LoadingState', () => {
  it('announces the label as a status and ticks the elapsed timer', () => {
    render(<LoadingState label="Searching the code" />)
    expect(screen.getByRole('status').textContent).toContain('Searching the code')
    expect(screen.getByTestId('elapsed').textContent).toBe('0.0s')
    act(() => {
      vi.advanceTimersByTime(2500)
    })
    expect(screen.getByTestId('elapsed').textContent).toBe('2.5s')
  })

  it('keeps the timer running when the label changes', () => {
    const { rerender } = render(<LoadingState label="Searching the code" />)
    act(() => {
      vi.advanceTimersByTime(1000)
    })
    rerender(<LoadingState label="Writing the answer" />)
    expect(screen.getByTestId('elapsed').textContent).toBe('1.0s')
    expect(screen.getByRole('status').textContent).toContain('Writing the answer')
  })

  it('animates through classes, never inline styles, so the reduced-motion CSS guard applies', () => {
    render(<LoadingState label="Searching the code" />)
    for (const cell of screen.getAllByTestId('loader-cell')) {
      expect(cell.className).toContain('bui-pixel')
      expect(cell.style.animation).toBe('')
    }
  })
})

describe('formatElapsed', () => {
  it('switches to minutes after 60 seconds', () => {
    expect(formatElapsed(4)).toBe('0.4s')
    expect(formatElapsed(625)).toBe('1m 2.5s')
  })
})
