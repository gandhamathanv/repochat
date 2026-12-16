// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { CodeBlock } from './CodeBlock'

afterEach(cleanup)

describe('CodeBlock', () => {
  it('copies the code text and confirms it', async () => {
    const writeText = vi.fn(() => Promise.resolve())
    vi.stubGlobal('navigator', { clipboard: { writeText } })
    render(
      <CodeBlock filename="a.py" copyText="x = 1" codeLabel="a.py">
        <code>x = 1</code>
      </CodeBlock>,
    )
    fireEvent.click(screen.getByRole('button', { name: 'Copy code' }))
    expect(writeText).toHaveBeenCalledWith('x = 1')
    await waitFor(() => expect(screen.getByRole('button', { name: 'Copied' })).toBeTruthy())
  })

  it('hides Copy without text and shows status instead of code', () => {
    render(
      <CodeBlock filename="a.py" copyText={null} codeLabel="a.py" status={<p>Loading…</p>}>
        <code>hidden</code>
      </CodeBlock>,
    )
    expect(screen.queryByRole('button', { name: 'Copy code' })).toBeNull()
    expect(screen.queryByText('hidden')).toBeNull()
    expect(screen.getByText('Loading…')).toBeTruthy()
  })

  it('toggles line wrapping, off by default', () => {
    render(
      <CodeBlock filename="a.py" copyText="x" codeLabel="a.py">
        <code>x</code>
      </CodeBlock>,
    )
    const toggle = screen.getByRole('button', { name: 'Wrap lines' })
    const code = screen.getByLabelText('a.py')
    expect(toggle.getAttribute('aria-pressed')).toBe('false')
    expect(code.getAttribute('data-wrap')).toBe('false')
    fireEvent.click(toggle)
    expect(toggle.getAttribute('aria-pressed')).toBe('true')
    expect(code.getAttribute('data-wrap')).toBe('true')
  })

  it('has no wrap toggle while showing status instead of code', () => {
    render(
      <CodeBlock filename="a.py" copyText={null} codeLabel="a.py" status={<p>Loading…</p>}>
        <code>x</code>
      </CodeBlock>,
    )
    expect(screen.queryByRole('button', { name: 'Wrap lines' })).toBeNull()
  })
})
