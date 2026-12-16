// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import type { SessionUsage as SessionUsageData } from '@/hooks/useSessionUsage'
import { SessionUsage } from './SessionUsage'

afterEach(cleanup)

const usage: SessionUsageData = {
  total: { input: 600, output: 400, total: 1000 },
  byModel: { 'gemini-x': 1000 },
  report: null,
}

describe('SessionUsage', () => {
  it('exposes the context meter and an accessible summary', () => {
    render(<SessionUsage usage={usage} contextWindow={10000} />)
    const meter = screen.getByRole('meter', { name: 'Context used' })
    expect(meter.getAttribute('aria-valuenow')).toBe('1000')
    expect(screen.getByRole('button').getAttribute('aria-label')).toMatch(/Session usage/)
  })

  it('is hidden until the session has used tokens', () => {
    const empty = { ...usage, total: { input: 0, output: 0, total: 0 }, byModel: {} }
    const { container } = render(<SessionUsage usage={empty} contextWindow={10000} />)
    expect(container.firstChild).toBeNull()
  })
})
