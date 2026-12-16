// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { SidebarProvider } from '@/components/ui/sidebar'
import { AppHeader } from './AppHeader'

beforeAll(() => {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: false,
    media: query,
    addEventListener() {},
    removeEventListener() {},
  }))
})
afterEach(cleanup)

const SHA = 'abc1234def5678'

function renderHeader(
  githubUrl: string | null,
  props: { newChatDisabled?: boolean; onNewChat?: () => void } = {},
) {
  render(
    <SidebarProvider>
      <AppHeader
        repoName="octo/repo"
        commitSha={SHA}
        githubUrl={githubUrl}
        theme="light"
        onToggleTheme={vi.fn()}
        onNewChat={props.onNewChat ?? vi.fn()}
        newChatDisabled={props.newChatDisabled ?? false}
      />
    </SidebarProvider>,
  )
}

describe('AppHeader', () => {
  it('shows repo name, short sha and a GitHub link', () => {
    renderHeader('https://github.com/octo/repo')
    expect(screen.getByText('octo/repo')).toBeTruthy()
    expect(screen.getByText('abc1234')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Open on GitHub' }).getAttribute('href')).toBe(
      'https://github.com/octo/repo',
    )
  })

  it('hides the GitHub link when there is no URL', () => {
    renderHeader(null)
    expect(screen.queryByRole('link', { name: 'Open on GitHub' })).toBeNull()
  })

  it('links the commit sha to the GitHub commit with an explanatory label', () => {
    renderHeader('https://github.com/octo/repo')
    const link = screen.getByRole('link', { name: 'Indexed at commit abc1234' })
    expect(link.getAttribute('href')).toBe(`https://github.com/octo/repo/commit/${SHA}`)
    expect(link.getAttribute('target')).toBe('_blank')
  })

  it('shows the sha as plain labelled text for non-GitHub repos', () => {
    renderHeader(null)
    expect(screen.queryByRole('link', { name: /Indexed at commit/ })).toBeNull()
    expect(screen.getByLabelText('Indexed at commit abc1234').textContent).toBe('abc1234')
  })

  it('calls onNewChat from an enabled New chat button', () => {
    const onNewChat = vi.fn()
    renderHeader(null, { onNewChat })
    fireEvent.click(screen.getByRole('button', { name: 'New chat' }))
    expect(onNewChat).toHaveBeenCalled()
  })

  it('disables New chat when told to', () => {
    renderHeader(null, { newChatDisabled: true })
    expect((screen.getByRole('button', { name: 'New chat' }) as HTMLButtonElement).disabled).toBe(
      true,
    )
  })

  it('offers an overflow menu for small screens and closes it with Escape', async () => {
    renderHeader('https://github.com/octo/repo')
    fireEvent.click(screen.getByRole('button', { name: 'More options' }))
    expect(await screen.findByRole('menuitem', { name: 'Toggle theme' })).toBeTruthy()
    expect(screen.getByRole('menuitem', { name: 'Open on GitHub' })).toBeTruthy()
    fireEvent.keyDown(screen.getByRole('menu'), { key: 'Escape' })
    await waitFor(() => expect(screen.queryByRole('menu')).toBeNull())
  })
})
