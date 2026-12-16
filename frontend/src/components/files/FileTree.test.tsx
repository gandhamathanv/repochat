// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { SidebarProvider } from '@/components/ui/sidebar'
import { TooltipProvider } from '@/components/ui/tooltip'
import type { FuzzyCandidate } from '@/lib/fuzzy'
import { FileTree } from './FileTree'

beforeAll(() => {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: false,
    media: query,
    addEventListener() {},
    removeEventListener() {},
  }))
})
afterEach(cleanup)

const file = (path: string): FuzzyCandidate => ({ path, kind: 'file', chunkCount: 1 })
const files = [file('api/tokens.py'), file('api/models/user.py'), file('README.md')]

function setup(activePath: string | null = null) {
  const onOpen = vi.fn()
  render(
    <TooltipProvider>
      <SidebarProvider>
        <FileTree files={files} activePath={activePath} onOpen={onOpen} />
      </SidebarProvider>
    </TooltipProvider>,
  )
  return { onOpen }
}

describe('FileTree', () => {
  it('shows top-level folders then files, with children hidden until expanded', () => {
    setup()
    expect(screen.getByText('Files')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'api' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'README.md' })).toBeTruthy()
    expect(screen.queryByText('tokens.py')).toBeNull()
  })

  it('expands and collapses folders, including nested ones', () => {
    setup()
    const api = screen.getByRole('button', { name: 'api' })
    expect(api.getAttribute('aria-expanded')).toBe('false')
    fireEvent.click(api)
    expect(api.getAttribute('aria-expanded')).toBe('true')
    expect(screen.getByRole('button', { name: 'tokens.py' })).toBeTruthy()
    expect(screen.queryByText('user.py')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'models' }))
    expect(screen.getByRole('button', { name: 'user.py' })).toBeTruthy()
    fireEvent.click(api)
    expect(screen.queryByText('tokens.py')).toBeNull()
    expect(screen.queryByText('user.py')).toBeNull()
  })

  it('opens a file by its full path and marks the active one', () => {
    const { onOpen } = setup('api/tokens.py')
    const tokens = screen.getByRole('button', { name: 'tokens.py' })
    expect(tokens.getAttribute('aria-current')).toBe('true')
    fireEvent.click(tokens)
    expect(onOpen).toHaveBeenCalledWith('api/tokens.py')
    fireEvent.click(screen.getByRole('button', { name: 'README.md' }))
    expect(onOpen).toHaveBeenLastCalledWith('README.md')
  })

  it('filters files fuzzily across folders', () => {
    const { onOpen } = setup()
    fireEvent.change(screen.getByLabelText('Filter files'), { target: { value: 'user' } })
    expect(screen.queryByRole('button', { name: 'README.md' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'api/models/user.py' }))
    expect(onOpen).toHaveBeenCalledWith('api/models/user.py')
    fireEvent.change(screen.getByLabelText('Filter files'), { target: { value: 'zzz' } })
    expect(screen.getByText('No files match')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'README.md' })).toBeNull()
    fireEvent.change(screen.getByLabelText('Filter files'), { target: { value: '' } })
    expect(screen.queryByText('No files match')).toBeNull()
    expect(screen.getByRole('button', { name: 'README.md' })).toBeTruthy()
  })

  it('collapses the whole group from its label', () => {
    setup()
    fireEvent.click(screen.getByRole('button', { name: 'Files' }))
    expect(screen.queryByRole('button', { name: 'README.md' })).toBeNull()
    expect(screen.queryByLabelText('Filter files')).toBeNull()
  })

  it('expands the parent folders of the active path', () => {
    setup('api/models/user.py')
    expect(screen.getByRole('button', { name: 'api' }).getAttribute('aria-expanded')).toBe('true')
    expect(screen.getByRole('button', { name: 'models' }).getAttribute('aria-expanded')).toBe(
      'true',
    )
    expect(screen.getByRole('button', { name: 'user.py' }).getAttribute('aria-current')).toBe(
      'true',
    )
    expect(screen.queryByRole('button', { name: 'tokens.py' })).toBeTruthy()
  })
})
