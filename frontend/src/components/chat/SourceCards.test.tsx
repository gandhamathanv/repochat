// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { source1 } from '@/test/fixtures'
import type { Source } from '@/types/api'
import { SourceCards } from './SourceCards'

afterEach(cleanup)

const make = (n: number): Source => ({ ...source1, n, path: `src/file${n}.py` })
const five = [1, 2, 3, 4, 5].map(make)

function renderCards(sources: Source[], expanded = false) {
  const onToggleExpanded = vi.fn()
  const onOpen = vi.fn()
  render(
    <SourceCards
      sources={sources}
      expanded={expanded}
      onToggleExpanded={onToggleExpanded}
      onOpen={onOpen}
    />,
  )
  return { onToggleExpanded, onOpen }
}

describe('SourceCards', () => {
  it('shows the top three sources and a Show all button when there are more', () => {
    const { onToggleExpanded } = renderCards(five)
    const region = screen.getByRole('region', { name: 'Sources' })
    expect(within(region).getAllByRole('listitem')).toHaveLength(3)
    fireEvent.click(screen.getByRole('button', { name: 'Show all 5' }))
    expect(onToggleExpanded).toHaveBeenCalled()
  })

  it('shows every source and Show fewer when expanded', () => {
    renderCards(five, true)
    expect(screen.getAllByRole('listitem')).toHaveLength(5)
    expect(screen.getByRole('button', { name: 'Show fewer' })).toBeTruthy()
  })

  it('has no toggle when there are three or fewer sources', () => {
    renderCards(five.slice(0, 3))
    expect(screen.queryByRole('button', { name: /^Show (all|fewer)/ })).toBeNull()
  })

  it('opens the clicked source', () => {
    const { onOpen } = renderCards([source1])
    fireEvent.click(screen.getByRole('button', { name: 'Open source 1: app/api/users.py:10-40' }))
    expect(onOpen).toHaveBeenCalledWith(source1)
  })

  it('shows a compact row with symbol, line count and file chip, snippet hidden', () => {
    renderCards([{ ...source1, snippet: 'a\nb\nc\nd\ne' }])
    const row = screen.getByRole('listitem')
    expect(row.textContent).toContain('list_users')
    expect(row.textContent).toContain('31 lines')
    expect(row.textContent).toContain('PY')
    expect(row.querySelector('pre')).toBeNull()
  })

  it('expands the snippet with its own button without opening the file', () => {
    const { onOpen } = renderCards([{ ...source1, snippet: 'a\nb\nc' }])
    const toggle = screen.getByRole('button', { name: 'Show snippet for source 1' })
    expect(toggle.getAttribute('aria-expanded')).toBe('false')
    fireEvent.click(toggle)
    expect(screen.getByRole('listitem').querySelector('pre')?.textContent).toBe('a\nb\nc')
    expect(screen.getByRole('button', { name: 'Hide snippet for source 1' })).toBeTruthy()
    expect(onOpen).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Hide snippet for source 1' }))
    expect(screen.getByRole('listitem').querySelector('pre')).toBeNull()
  })

  it('renders nothing without sources', () => {
    const { container } = render(
      <SourceCards sources={[]} expanded={false} onToggleExpanded={vi.fn()} onOpen={vi.fn()} />,
    )
    expect(container.firstChild).toBeNull()
  })
})
