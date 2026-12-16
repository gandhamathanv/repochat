// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { FileContent } from '@/types/api'
import { FileViewer } from './FileViewer'

afterEach(cleanup)

const file: FileContent = {
  path: 'api/tokens.py',
  language: 'python',
  line_count: 3,
  content: 'import os\n\nx = 1\n',
  url: 'https://github.com/o/r/blob/abc/api/tokens.py',
}

function setup(props: Partial<React.ComponentProps<typeof FileViewer>> = {}) {
  const onAsk = vi.fn()
  const onClose = vi.fn()
  render(
    <FileViewer
      path="api/tokens.py"
      file={file}
      loading={false}
      error={null}
      onClose={onClose}
      onAsk={onAsk}
      {...props}
    />,
  )
  return { onAsk, onClose }
}

describe('FileViewer', () => {
  it('shows path, language, line count and numbered lines without a phantom last line', () => {
    setup()
    expect(screen.getByText('api/tokens.py')).toBeTruthy()
    expect(screen.getByText('3 lines · python')).toBeTruthy()
    expect(screen.getAllByTestId('line-number').map((n) => n.textContent)).toEqual(['1', '2', '3'])
    expect(screen.getByText('import os')).toBeTruthy()
  })

  it('links to GitHub when the file has a url', () => {
    setup()
    expect(screen.getByRole('link', { name: /View on GitHub/ }).getAttribute('href')).toBe(file.url)
  })

  it('omits the GitHub link for zip repos', () => {
    setup({ file: { ...file, url: null } })
    expect(screen.queryByRole('link')).toBeNull()
  })

  it('asks about the file with its path and closes', () => {
    const { onAsk, onClose } = setup()
    fireEvent.click(screen.getByRole('button', { name: /Ask about this file/ }))
    expect(onAsk).toHaveBeenCalledWith('api/tokens.py')
    fireEvent.click(screen.getByRole('button', { name: 'Close file viewer' }))
    expect(onClose).toHaveBeenCalledOnce()
  })

  it('shows loading and error states without content, and disables asking', () => {
    setup({ file: null, loading: true })
    expect(screen.getByText('Loading…')).toBeTruthy()
    expect(
      (screen.getByRole('button', { name: /Ask about this file/ }) as HTMLButtonElement).disabled,
    ).toBe(true)
    cleanup()
    setup({ file: null, error: 'Re-index this repository to view its files.' })
    expect(screen.getByRole('alert').textContent).toContain('Re-index')
  })
})

describe('FileViewer highlights', () => {
  const big: FileContent = {
    ...file,
    line_count: 12,
    content: Array.from({ length: 12 }, (_, i) => `l${i + 1}`).join('\n'),
  }
  const highlights = [
    { n: 1, start_line: 2, end_line: 4 },
    { n: 3, start_line: 8, end_line: 9 },
  ]
  const lineEl = (text: string) => screen.getByText(text).parentElement as HTMLElement

  it('marks highlighted and focused lines and shows a badge at each range start', () => {
    setup({ file: big, highlights, focusN: 1 })
    expect(lineEl('l1').hasAttribute('data-highlight')).toBe(false)
    expect(lineEl('l2').hasAttribute('data-highlight')).toBe(true)
    expect(lineEl('l4').hasAttribute('data-focus')).toBe(true)
    expect(lineEl('l8').hasAttribute('data-highlight')).toBe(true)
    expect(lineEl('l8').hasAttribute('data-focus')).toBe(false)
    expect(screen.getAllByTestId('range-badge').map((b) => b.textContent)).toEqual(['1', '3'])
  })

  it('moves the focus when a reference chip is clicked', () => {
    setup({ file: big, highlights, focusN: 1 })
    const second = screen.getByRole('button', { name: '[3] 8–9' })
    expect(second.getAttribute('aria-pressed')).toBe('false')
    fireEvent.click(second)
    expect(second.getAttribute('aria-pressed')).toBe('true')
    expect(lineEl('l8').hasAttribute('data-focus')).toBe(true)
    expect(lineEl('l2').hasAttribute('data-focus')).toBe(false)
  })

  it('scrolls the focused range start into view when supported and does not crash otherwise', () => {
    const scroll = vi.fn()
    Element.prototype.scrollIntoView = scroll
    setup({ file: big, highlights, focusN: 3 })
    expect(scroll).toHaveBeenCalledWith({ block: 'start' })
    cleanup()
    Reflect.deleteProperty(Element.prototype, 'scrollIntoView')
    expect(() => setup({ file: big, highlights, focusN: 3 })).not.toThrow()
  })

  it('links GitHub to the focused range', () => {
    setup({ file: big, highlights, focusN: 3 })
    expect(screen.getByRole('link', { name: /View on GitHub/ }).getAttribute('href')).toBe(
      `${file.url}#L8-L9`,
    )
  })

  it('shows no references row without highlights', () => {
    setup({ file: big })
    expect(screen.queryByText('References in this file')).toBeNull()
  })
})
