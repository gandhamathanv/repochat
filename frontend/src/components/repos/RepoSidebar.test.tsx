// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { SidebarProvider, SidebarTrigger } from '@/components/ui/sidebar'
import { TooltipProvider } from '@/components/ui/tooltip'
import type { Repo } from '@/types/api'
import { RepoSidebar } from './RepoSidebar'

beforeAll(() => {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: false,
    media: query,
    addEventListener() {},
    removeEventListener() {},
  }))
})
afterEach(cleanup)

const repo: Repo = {
  id: 'r1',
  name: 'octo/repo',
  source: 'github',
  url: 'https://github.com/octo/repo',
  commit_sha: 'abc1234def',
  status: 'ready',
  progress: 1,
  file_count: 3,
  chunk_count: 9,
  error: null,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
}

function setup(
  onDelete: (id: string) => Promise<void> = () => Promise.resolve(),
  extra: Partial<React.ComponentProps<typeof RepoSidebar>> = {},
  repos: Repo[] = [repo],
) {
  const onSelect = vi.fn()
  const onAdd = vi.fn()
  render(
    <TooltipProvider>
      <SidebarProvider>
        <RepoSidebar
          repos={repos}
          selectedId="r1"
          loading={false}
          error={null}
          onSelect={onSelect}
          onDelete={onDelete}
          onAdd={onAdd}
          {...extra}
        />
      </SidebarProvider>
    </TooltipProvider>,
  )
  return { onSelect, onAdd }
}

describe('RepoSidebar', () => {
  it('selects a repo and opens the add dialog', () => {
    const { onSelect, onAdd } = setup()
    fireEvent.click(screen.getByText('octo/repo'))
    expect(onSelect).toHaveBeenCalledWith('r1')
    fireEvent.click(screen.getByRole('button', { name: 'Add repository' }))
    expect(onAdd).toHaveBeenCalledOnce()
  })

  it('confirms before deleting', async () => {
    const onDelete = vi.fn(() => Promise.resolve())
    setup(onDelete)
    fireEvent.click(screen.getByRole('button', { name: 'Delete octo/repo' }))
    expect(screen.getByRole('group', { name: 'Confirm deleting octo/repo' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
    await waitFor(() => expect(onDelete).toHaveBeenCalledWith('r1'))
  })

  it('shows the error when deleting fails', async () => {
    setup(() => Promise.reject(new Error('nope')))
    fireEvent.click(screen.getByRole('button', { name: 'Delete octo/repo' }))
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
    expect((await screen.findByRole('alert')).textContent).toBe('nope')
  })

  describe('indexing stages', () => {
    it('expands an indexing repo into stage rows with its progress', () => {
      setup(undefined, {}, [{ ...repo, status: 'parsing', progress: 0.4 }])
      const stage = (label: string) =>
        screen.getByText(label).closest('li')?.getAttribute('data-state')
      expect(stage('Fetch')).toBe('done')
      expect(stage('Parse')).toBe('active')
      expect(stage('Embed')).toBe('pending')
      expect(screen.getByText('40%', { selector: 'li span' })).toBeTruthy()
    })

    it('shows no stage rows for a ready repo', () => {
      setup()
      expect(screen.queryByRole('list', { name: 'Indexing progress' })).toBeNull()
    })

    it('shows the error of a failed repo instead of stage rows', () => {
      setup(undefined, {}, [{ ...repo, status: 'failed', error: 'Repository not found' }])
      expect(screen.getByText('Repository not found')).toBeTruthy()
      expect(screen.queryByRole('list', { name: 'Indexing progress' })).toBeNull()
    })
  })

  describe('repository search', () => {
    const other: Repo = { ...repo, id: 'r2', name: 'acme/api' }

    it('filters repositories live and reports no match', () => {
      setup(undefined, {}, [repo, other])
      fireEvent.click(screen.getByRole('button', { name: 'Search repositories' }))
      const field = screen.getByRole('searchbox', { name: 'Search repositories' })
      fireEvent.change(field, { target: { value: 'acme' } })
      expect(screen.queryByText('octo/repo')).toBeNull()
      expect(screen.getByText('acme/api')).toBeTruthy()
      fireEvent.change(field, { target: { value: 'zzz' } })
      expect(screen.getByText('No repositories match')).toBeTruthy()
    })
  })

  it('has no collapse button of its own; the header trigger is the only toggle', () => {
    setup()
    expect(screen.queryByRole('button', { name: 'Collapse sidebar' })).toBeNull()
  })

  describe('footer facts', () => {
    const files = [
      { path: 'a.py', kind: 'file' as const, chunkCount: 1 },
      { path: 'b.py', kind: 'file' as const, chunkCount: 1 },
    ]

    it('shows file count and short commit for the selected ready repo', () => {
      setup(undefined, { files })
      expect(screen.getByText('2 files indexed · commit abc1234')).toBeTruthy()
      expect(screen.queryByText('Answers cite the code they come from.')).toBeNull()
    })

    it('is removed when the repo is not ready or nothing is selected', () => {
      setup(undefined, { files }, [{ ...repo, status: 'embedding' }])
      expect(screen.queryByText(/files indexed|commit /)).toBeNull()
    })
  })

  describe('files tree', () => {
    const files = [
      { path: 'api/tokens.py', kind: 'file' as const, chunkCount: 1 },
      { path: 'README.md', kind: 'file' as const, chunkCount: 1 },
    ]
    const open = vi.fn()

    it('shows the Files group under the repositories for a ready repo and opens files', () => {
      setup(undefined, { files, onOpenFile: open })
      fireEvent.click(screen.getByRole('button', { name: 'api' }))
      fireEvent.click(screen.getByRole('button', { name: 'tokens.py' }))
      expect(open).toHaveBeenCalledWith('api/tokens.py')
    })

    it('is hidden for a repo that is not ready or without the handler', () => {
      setup(undefined, { files, onOpenFile: open }, [{ ...repo, status: 'embedding' }])
      expect(screen.queryByText('Files')).toBeNull()
      cleanup()
      setup(undefined, { files })
      expect(screen.queryByText('Files')).toBeNull()
    })

    it('closes the mobile sidebar sheet when a file is opened', async () => {
      vi.stubGlobal('matchMedia', (query: string) => ({
        matches: true,
        media: query,
        addEventListener() {},
        removeEventListener() {},
      }))
      const onOpenFile = vi.fn()
      render(
        <TooltipProvider>
          <SidebarProvider>
            <SidebarTrigger />
            <RepoSidebar
              repos={[repo]}
              selectedId="r1"
              loading={false}
              error={null}
              onSelect={vi.fn()}
              onDelete={() => Promise.resolve()}
              onAdd={vi.fn()}
              files={files}
              onOpenFile={onOpenFile}
            />
          </SidebarProvider>
        </TooltipProvider>,
      )
      fireEvent.click(screen.getByRole('button', { name: /toggle sidebar/i }))
      fireEvent.click(await screen.findByRole('button', { name: 'README.md' }))
      expect(onOpenFile).toHaveBeenCalledWith('README.md')
      await waitFor(() => expect(screen.queryByRole('button', { name: 'README.md' })).toBeNull())
    })
  })
})
