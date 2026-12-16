// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { source1 } from '@/test/fixtures'
import type { Source } from '@/types/api'
import { AnswerActions } from './AnswerActions'

afterEach(cleanup)

const make = (n: number, ext: string): Source => ({ ...source1, n, path: `src/f${n}.${ext}` })

function renderActions(props: Partial<Parameters<typeof AnswerActions>[0]> = {}) {
  const onToggleSources = vi.fn()
  const onRegenerate = vi.fn()
  render(
    <AnswerActions
      content="the answer"
      sources={[source1]}
      sourcesExpanded={false}
      onToggleSources={onToggleSources}
      onRegenerate={onRegenerate}
      {...props}
    >
      <span>usage pill</span>
    </AnswerActions>,
  )
  return { onToggleSources, onRegenerate }
}

describe('AnswerActions', () => {
  it('copies the answer text', () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    vi.stubGlobal('navigator', { clipboard: { writeText } })
    renderActions()
    fireEvent.click(screen.getByRole('button', { name: 'Copy answer' }))
    expect(writeText).toHaveBeenCalledWith('the answer')
    vi.unstubAllGlobals()
  })

  it('hides copy while there is no answer text', () => {
    renderActions({ content: '' })
    expect(screen.queryByRole('button', { name: 'Copy answer' })).toBeNull()
  })

  it('regenerates when allowed and hides the button otherwise', () => {
    const { onRegenerate } = renderActions()
    fireEvent.click(screen.getByRole('button', { name: 'Regenerate answer' }))
    expect(onRegenerate).toHaveBeenCalled()
    cleanup()
    renderActions({ onRegenerate: null })
    expect(screen.queryByRole('button', { name: 'Regenerate answer' })).toBeNull()
  })

  it('summarises a single source as plain text, not a toggle', () => {
    renderActions()
    expect(screen.getByText('1 source')).toBeTruthy()
    expect(screen.queryByRole('button', { name: /source/ })).toBeNull()
  })

  it('counts many sources, stacks distinct file types, and toggles the list', () => {
    const sources = [make(1, 'py'), make(2, 'ts'), make(3, 'py'), make(4, 'md')]
    const { onToggleSources } = renderActions({ sources })
    const toggle = screen.getByRole('button', { name: /4 sources/ })
    expect(toggle.getAttribute('aria-expanded')).toBe('false')
    expect(toggle.textContent).toBe('PYTSMD4 sources')
    fireEvent.click(toggle)
    expect(onToggleSources).toHaveBeenCalled()
  })

  it('renders the usage slot', () => {
    renderActions()
    expect(screen.getByText('usage pill')).toBeTruthy()
  })
})
