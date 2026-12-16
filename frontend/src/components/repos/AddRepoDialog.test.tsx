// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/api/errors'
import { AddRepoDialog } from './AddRepoDialog'

afterEach(cleanup)

function setup(onAddUrl = vi.fn().mockResolvedValue(undefined)) {
  const onOpenChange = vi.fn()
  render(
    <AddRepoDialog open onOpenChange={onOpenChange} onAddUrl={onAddUrl} onUploadZip={vi.fn()} />,
  )
  const input = screen.getByLabelText('Repository URL') as HTMLInputElement
  const submit = screen.getByRole('button', { name: 'Add repository' }) as HTMLButtonElement
  return { onAddUrl, onOpenChange, input, submit }
}

describe('AddRepoDialog', () => {
  it('keeps submit enabled and shows the validation message for an empty URL', () => {
    const { input, submit, onAddUrl } = setup()
    expect(submit.disabled).toBe(false)
    fireEvent.click(submit)
    expect(screen.getByRole('alert').textContent).toBe(
      'Enter a URL like https://github.com/owner/repo',
    )
    expect(input.getAttribute('aria-invalid')).toBe('true')
    expect(input.getAttribute('aria-describedby')).toBe(screen.getByRole('alert').id)
    expect(document.activeElement).toBe(input)
    expect(onAddUrl).not.toHaveBeenCalled()
  })

  it('rejects a non-GitHub URL on submit', () => {
    const { input, submit, onAddUrl } = setup()
    fireEvent.change(input, { target: { value: 'https://gitlab.com/o/r' } })
    fireEvent.click(submit)
    expect(screen.getByRole('alert')).toBeTruthy()
    expect(onAddUrl).not.toHaveBeenCalled()
  })

  it('opens on the zip tab when asked and keeps submit disabled until a file is chosen', () => {
    render(
      <AddRepoDialog
        open
        onOpenChange={vi.fn()}
        onAddUrl={vi.fn()}
        onUploadZip={vi.fn()}
        initialTab="zip"
      />,
    )
    expect(
      (screen.getByRole('button', { name: 'Add repository' }) as HTMLButtonElement).disabled,
    ).toBe(true)
    expect(screen.getByLabelText('Zip file')).toBeTruthy()
  })

  it('describes the flow without repeating the placeholder', () => {
    setup()
    expect(
      screen.getByText(
        'Paste a public GitHub URL or upload a .zip. Indexing progress shows in the sidebar.',
      ),
    ).toBeTruthy()
  })

  it('submits a valid URL and closes', async () => {
    const { input, submit, onAddUrl, onOpenChange } = setup()
    fireEvent.change(input, { target: { value: 'https://github.com/owner/repo' } })
    expect(submit.disabled).toBe(false)
    fireEvent.click(submit)
    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false))
    expect(onAddUrl).toHaveBeenCalledWith('https://github.com/owner/repo')
  })

  it('shows the ApiError message and stays open on failure', async () => {
    const onAddUrl = vi
      .fn()
      .mockRejectedValue(new ApiError('invalid_input', 'Repository not found', 422))
    const { input, submit, onOpenChange } = setup(onAddUrl)
    fireEvent.change(input, { target: { value: 'https://github.com/owner/repo' } })
    fireEvent.click(submit)
    expect((await screen.findByRole('alert')).textContent).toBe('Repository not found')
    expect(onOpenChange).not.toHaveBeenCalled()
  })
})
