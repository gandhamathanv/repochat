// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { NoRepoState } from './NoRepoState'

afterEach(cleanup)

describe('NoRepoState', () => {
  it('first run: inline URL form, what happens next, and a zip link', () => {
    const onChooseZip = vi.fn()
    render(<NoRepoState hasRepos={false} onAddUrl={vi.fn()} onChooseZip={onChooseZip} />)
    expect(screen.getByLabelText('Repository URL')).toBeTruthy()
    expect(
      screen.getByText('We index the code, then you can ask questions with cited sources.'),
    ).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Upload a .zip instead' }))
    expect(onChooseZip).toHaveBeenCalledOnce()
  })

  it('submits the inline form through the shared handler', async () => {
    const onAddUrl = vi.fn().mockResolvedValue(undefined)
    render(<NoRepoState hasRepos={false} onAddUrl={onAddUrl} onChooseZip={vi.fn()} />)
    fireEvent.change(screen.getByLabelText('Repository URL'), {
      target: { value: 'https://github.com/o/r' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Add repository' }))
    await waitFor(() => expect(onAddUrl).toHaveBeenCalledWith('https://github.com/o/r'))
  })

  it('with repos but none selected, points at the sidebar', () => {
    render(<NoRepoState hasRepos onAddUrl={vi.fn()} onChooseZip={vi.fn()} />)
    expect(screen.getByText('Select a repository in the sidebar.')).toBeTruthy()
    expect(screen.queryByLabelText('Repository URL')).toBeNull()
  })
})
