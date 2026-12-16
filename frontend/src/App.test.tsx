// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import type { ChatTurn } from '@/hooks/useChat'
import { source1, makeRepo } from '@/test/fixtures'
import type { FileContent, Source } from '@/types/api'
import { ThemeProvider } from '@/hooks/ThemeProvider'
import App from './App'

const repo = makeRepo()
const turns: { current: ChatTurn[] } = { current: [] }
const fileState = vi.hoisted(() => ({
  result: { file: null, loading: false, error: null } as {
    file: FileContent | null
    loading: boolean
    error: string | null
  },
  requested: [] as (string | null)[],
}))

vi.mock('@/hooks/useRepos', () => ({
  useRepos: () => ({
    repos: [repo],
    selectedId: repo.id,
    loading: false,
    error: null,
    select: vi.fn(),
    replace: vi.fn(),
    addByUrl: vi.fn(),
    upload: vi.fn(),
    remove: vi.fn(),
  }),
}))
vi.mock('@/hooks/useChat', () => ({
  useChat: () => ({
    turns: turns.current,
    streaming: false,
    send: vi.fn(),
    retry: vi.fn(),
    stop: vi.fn(),
  }),
}))
vi.mock('@/hooks/useRepoFiles', () => ({
  useRepoFiles: () => [
    { path: 'app/api/users.py', kind: 'file', chunkCount: 2 },
    { path: 'README.md', kind: 'file', chunkCount: 1 },
  ],
}))
vi.mock('@/hooks/useIngestStatus', () => ({ useIngestStatus: vi.fn() }))
vi.mock('@/hooks/useSessionUsage', () => ({
  useSessionUsage: () => ({
    total: { input: 0, output: 0, total: 0 },
    byModel: {},
    report: null,
  }),
}))
vi.mock('@/hooks/useFileContent', () => ({
  useFileContent: (_repoId: string | null, path: string | null) => {
    fileState.requested.push(path)
    return path ? fileState.result : { file: null, loading: false, error: null }
  },
}))

const src = (n: number, path: string, start: number, end: number): Source => ({
  ...source1,
  n,
  path,
  start_line: start,
  end_line: end,
  snippet: `snippet of ${n}`,
})

const usersFile: FileContent = {
  path: 'app/api/users.py',
  language: 'python',
  line_count: 60,
  content: Array.from({ length: 60 }, (_, i) => `line ${i + 1}`).join('\n'),
  url: 'https://github.com/o/r/blob/abc/app/api/users.py',
}

function answer(sources: Source[]): ChatTurn {
  return {
    id: 't1',
    role: 'assistant',
    content: sources.map((source) => `See [${source.n}].`).join(' '),
    mentions: [],
    sources,
    usage: null,
    timings: null,
    status: 'complete',
    refused: false,
    error: null,
  }
}

beforeAll(() => {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: query.startsWith('(min-width'),
    media: query,
    addEventListener() {},
    removeEventListener() {},
  }))
})
beforeEach(() => {
  fileState.result = { file: usersFile, loading: false, error: null }
  fileState.requested = []
})
afterEach(cleanup)

function renderApp() {
  render(
    <ThemeProvider>
      <App />
    </ThemeProvider>,
  )
}

const marker = (n: number, path: string, start: number, end: number) =>
  screen.getByRole('button', { name: `Source ${n}: ${path}:${start}-${end}` })

describe('App source panel', () => {
  it('opens the whole file with every same-file citation highlighted and the file selected', () => {
    turns.current = [
      answer([
        src(1, 'app/api/users.py', 10, 20),
        src(2, 'README.md', 1, 3),
        src(3, 'app/api/users.py', 40, 50),
      ]),
    ]
    renderApp()
    fireEvent.click(marker(1, 'app/api/users.py', 10, 20))

    const viewer = screen.getByRole('complementary', { name: 'File' })
    expect(fileState.requested.at(-1)).toBe('app/api/users.py')
    const highlighted = viewer.querySelectorAll('[data-highlight]')
    expect(highlighted).toHaveLength(11 + 11)
    expect(viewer.querySelectorAll('[data-focus]')).toHaveLength(11)
    expect(
      within(viewer)
        .getAllByTestId('range-badge')
        .map((b) => b.textContent),
    ).toEqual(['1', '3'])
    expect(screen.getByRole('button', { name: 'users.py' }).getAttribute('aria-current')).toBe(
      'true',
    )
  })

  it('falls back to the snippet for synthetic repo-fact sources', () => {
    turns.current = [answer([src(1, '<repo>', 1, 1)])]
    renderApp()
    fireEvent.click(screen.getByRole('button', { name: 'Source 1: <repo>:1' }))
    expect(screen.getByRole('complementary', { name: 'Source' })).toBeTruthy()
    expect(fileState.requested.at(-1)).toBeNull()
  })

  it('falls back to the snippet while the file loads or when it is missing', () => {
    turns.current = [answer([src(1, 'app/api/users.py', 10, 20)])]
    fileState.result = { file: null, loading: true, error: null }
    renderApp()
    fireEvent.click(marker(1, 'app/api/users.py', 10, 20))
    const panel = screen.getByRole('complementary', { name: 'Source' })
    expect(within(panel).getByText('snippet of 1')).toBeTruthy()
    cleanup()

    fileState.result = { file: null, loading: false, error: 'Re-index this repository.' }
    renderApp()
    fireEvent.click(marker(1, 'app/api/users.py', 10, 20))
    expect(screen.getByRole('complementary', { name: 'Source' })).toBeTruthy()
  })

  it('closes the code panel with Escape', () => {
    turns.current = [answer([src(1, 'app/api/users.py', 10, 20)])]
    renderApp()
    fireEvent.click(marker(1, 'app/api/users.py', 10, 20))
    const viewer = screen.getByRole('complementary', { name: 'File' })
    fireEvent.keyDown(viewer, { key: 'Escape' })
    expect(screen.queryByRole('complementary', { name: 'File' })).toBeNull()
  })
})
