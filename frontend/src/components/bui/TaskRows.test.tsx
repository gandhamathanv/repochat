// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { ingestStages } from '@/lib/ingestStages'
import { TaskRows } from './TaskRows'

afterEach(cleanup)

const stateOf = (label: string) =>
  screen.getByText(label).closest('li')?.getAttribute('data-state') ?? null

describe('TaskRows', () => {
  it('renders done, active and pending rows for a repo being parsed', () => {
    render(<TaskRows rows={ingestStages('parsing')} activeDetail="40%" />)
    expect(stateOf('Fetch')).toBe('done')
    expect(stateOf('Parse')).toBe('active')
    expect(stateOf('Embed')).toBe('pending')
    expect(stateOf('Ready')).toBe('pending')
    expect(screen.getByText('Parse').closest('li')?.getAttribute('aria-current')).toBe('step')
    expect(screen.getByText('40%')).toBeTruthy()
  })

  it('shows the percentage only on the active row', () => {
    render(<TaskRows rows={ingestStages('queued')} activeDetail="0%" />)
    expect(screen.queryByText('0%')).toBeNull()
  })

  it('renders every row done when ready', () => {
    render(<TaskRows rows={ingestStages('ready')} />)
    for (const label of ['Fetch', 'Parse', 'Embed', 'Ready']) expect(stateOf(label)).toBe('done')
  })
})
