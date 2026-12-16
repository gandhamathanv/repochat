// @vitest-environment jsdom
import { cleanup, render } from '@testing-library/react'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import type { Source } from '@/types/api'
import { MarkdownAnswer } from './MarkdownAnswer'

class StubObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}

beforeAll(() => {
  vi.stubGlobal('ResizeObserver', StubObserver)
  vi.stubGlobal('IntersectionObserver', StubObserver)
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: false,
    media: query,
    addEventListener() {},
    removeEventListener() {},
  }))
})

afterEach(cleanup)

function renderMarkdown(content: string) {
  return render(
    <MarkdownAnswer content={content} sources={[]} streaming={false} onOpenSource={() => {}} />,
  )
}

describe('MarkdownAnswer security', () => {
  it('does not render remote markdown images', () => {
    const { container } = renderMarkdown('![x](https://evil.example/?q=secret)')
    expect(container.querySelector('img')).toBeNull()
    expect(container.innerHTML).not.toContain('evil.example')
    expect(container.textContent).toContain('x')
  })

  it('does not render raw html images', () => {
    const { container } = renderMarkdown('<img src="https://evil.example/?q=secret" alt="y">')
    expect(container.querySelector('img')).toBeNull()
    expect(container.innerHTML).not.toContain('evil.example')
  })

  it('never renders javascript: or data: hrefs', () => {
    const { container } = renderMarkdown(
      '[click](javascript:alert(1)) [d](data:text/html,<script>alert(1)</script>)',
    )
    expect(container.innerHTML).not.toMatch(/javascript:/i)
    expect(container.innerHTML).not.toMatch(/data:text/i)
    expect(container.querySelector('a[href^="javascript:"]')).toBeNull()
  })
})

describe('MarkdownAnswer citations', () => {
  it('removes invalid markers in prose but leaves code untouched', () => {
    const { container } = renderMarkdown('Use a [9] value `a[9]`\n\n```\nb[9] = 1\n```')
    const prose = container.querySelector('p')
    expect(prose?.textContent).toBe('Use a value a[9]')
    expect(container.textContent).toContain('b[9] = 1')
  })
})

describe('MarkdownAnswer headings', () => {
  it('turns [n] in a heading into a citation, not literal text', () => {
    const source: Source = {
      n: 1,
      path: 'api/posts.py',
      start_line: 1,
      end_line: 9,
      symbol: null,
      language: 'python',
      kind: 'code',
      snippet: 'x',
      url: null,
    }
    const { container } = render(
      <MarkdownAnswer
        content={'### Posts [1]\n\nBody [1].'}
        sources={[source]}
        streaming={false}
        onOpenSource={() => {}}
      />,
    )
    const heading = container.querySelector('h3')
    expect(heading?.textContent).not.toContain('[1]')
    expect(heading?.querySelector('button')).not.toBeNull()
  })
})
