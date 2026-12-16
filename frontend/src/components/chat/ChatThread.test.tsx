// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { EXAMPLE_QUESTIONS } from '@/lib/examples'
import { ChatThread } from './ChatThread'

afterEach(cleanup)

function setup(canAsk: boolean) {
  const onAsk = vi.fn()
  render(
    <ChatThread
      turns={[]}
      canAsk={canAsk}
      onAsk={onAsk}
      onOpenSource={vi.fn()}
      onRetry={vi.fn()}
    />,
  )
  return onAsk
}

describe('ChatThread empty state', () => {
  it('asks the clicked example question', () => {
    const onAsk = setup(true)
    fireEvent.click(screen.getByRole('button', { name: new RegExp(EXAMPLE_QUESTIONS[0] ?? '') }))
    expect(onAsk).toHaveBeenCalledWith(EXAMPLE_QUESTIONS[0])
  })

  it('disables examples when the repo cannot be queried', () => {
    setup(false)
    const buttons = screen.getAllByRole('button')
    expect(buttons).toHaveLength(EXAMPLE_QUESTIONS.length)
    expect(buttons.every((button) => (button as HTMLButtonElement).disabled)).toBe(true)
  })
})
