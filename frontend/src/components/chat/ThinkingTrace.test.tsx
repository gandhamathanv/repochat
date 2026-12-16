// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { usage } from '@/test/fixtures'
import { ThinkingTrace } from './ThinkingTrace'

afterEach(cleanup)

const timings = { rewrite: 300, retrieve: 40, generate: 1500, total: 2140 }
const withoutRewrite = { ...usage, steps: usage.steps.filter((step) => step.step === 'answer') }

describe('ThinkingTrace', () => {
  it('is collapsed by default and titled with the total time', () => {
    render(<ThinkingTrace usage={usage} timings={timings} sourceCount={4} />)
    const toggle = screen.getByRole('button', { name: 'Worked for 2.1s' })
    expect(toggle.getAttribute('aria-expanded')).toBe('false')
    expect(screen.queryByText('Searched the code')).toBeNull()
  })

  it('expands to the steps built from usage, sources and timings', () => {
    render(<ThinkingTrace usage={usage} timings={timings} sourceCount={4} />)
    fireEvent.click(screen.getByRole('button', { name: /Worked for/ }))
    const items = screen.getAllByRole('listitem').map((item) => item.textContent)
    expect(items).toEqual([
      'Rewrote the follow-upgemini-3.6-flash · 0.3s',
      'Searched the code4 sources · 0.0s',
      'Wrote the answergemini-3.8-flash · 1.5s',
    ])
  })

  it('shows the rewrite step only when usage reports one', () => {
    render(<ThinkingTrace usage={withoutRewrite} timings={timings} sourceCount={2} />)
    fireEvent.click(screen.getByRole('button', { name: /Worked for/ }))
    expect(screen.queryByText('Rewrote the follow-up')).toBeNull()
    expect(screen.getByText('Searched the code')).toBeTruthy()
  })

  it('collapses again on a second click', () => {
    render(<ThinkingTrace usage={usage} timings={timings} sourceCount={4} />)
    const toggle = screen.getByRole('button', { name: /Worked for/ })
    fireEvent.click(toggle)
    fireEvent.click(toggle)
    expect(screen.queryByText('Searched the code')).toBeNull()
  })

  it('falls back to a plain title when no total time was reported', () => {
    render(<ThinkingTrace usage={null} timings={{}} sourceCount={0} />)
    expect(screen.getByRole('button', { name: 'Worked' })).toBeTruthy()
  })

  it('shows a refused turn as a search with no match and no generate step', () => {
    render(
      <ThinkingTrace
        usage={null}
        timings={{ retrieve: 200, total: 250 }}
        sourceCount={0}
        refused
      />,
    )
    fireEvent.click(screen.getByRole('button', { name: /Worked for/ }))
    expect(screen.getAllByRole('listitem').map((item) => item.textContent)).toEqual([
      'Searched the codeno matching code · 0.2s',
    ])
    expect(screen.queryByText(/model/)).toBeNull()
  })
})
