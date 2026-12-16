// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { usage } from '@/test/fixtures'
import { UsageChip } from './UsageChip'

afterEach(cleanup)

describe('UsageChip', () => {
  it('shows a ~ estimate with unknown input while streaming before usage', () => {
    render(<UsageChip usage={null} streaming content={'a'.repeat(400)} />)
    expect(screen.getByTestId('usage-chip').textContent).toBe('~100 tokens')
  })

  it('shows exact numbers without ~ once finished', () => {
    render(<UsageChip usage={usage} streaming={false} content="done" />)
    expect(screen.getByTestId('usage-chip').textContent).toBe('2.2k tokens')
  })

  it('is hidden when the finished answer used no tokens', () => {
    const zero = { ...usage, steps: [], total: { input: 0, output: 0, total: 0 } }
    const { container } = render(<UsageChip usage={zero} streaming={false} content="" />)
    expect(container.firstChild).toBeNull()
  })

  it('renders nothing when idle without usage', () => {
    const { container } = render(<UsageChip usage={null} streaming={false} content="" />)
    expect(container.firstChild).toBeNull()
  })
})
