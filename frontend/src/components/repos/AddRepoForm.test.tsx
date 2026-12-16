// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AddRepoForm } from './AddRepoForm'

afterEach(cleanup)

function setup(onAddUrl = vi.fn().mockResolvedValue(undefined)) {
  const onAdded = vi.fn()
  render(<AddRepoForm onAddUrl={onAddUrl} onAdded={onAdded} />)
  return {
    onAddUrl,
    onAdded,
    input: screen.getByLabelText('Repository URL') as HTMLInputElement,
    submit: screen.getByRole('button', { name: 'Add repository' }),
  }
}

describe('AddRepoForm', () => {
  it('shows the validation message and focuses the field when submitted empty', () => {
    const { input, submit, onAddUrl } = setup()
    fireEvent.click(submit)
    expect(screen.getByRole('alert').textContent).toContain('github.com/owner/repo')
    expect(input.getAttribute('aria-invalid')).toBe('true')
    expect(document.activeElement).toBe(input)
    expect(onAddUrl).not.toHaveBeenCalled()
  })

  it('clears the message when the user types again', () => {
    const { input, submit } = setup()
    fireEvent.click(submit)
    fireEvent.change(input, { target: { value: 'h' } })
    expect(screen.queryByRole('alert')).toBeNull()
    expect(input.getAttribute('aria-invalid')).toBe('false')
  })

  it('calls the handler with the trimmed URL and then onAdded', async () => {
    const { input, submit, onAddUrl, onAdded } = setup()
    fireEvent.change(input, { target: { value: ' https://github.com/owner/repo ' } })
    fireEvent.click(submit)
    await waitFor(() => expect(onAdded).toHaveBeenCalledOnce())
    expect(onAddUrl).toHaveBeenCalledWith('https://github.com/owner/repo')
  })

  it('shows a server error and does not call onAdded', async () => {
    const { input, submit, onAdded } = setup(
      vi.fn().mockRejectedValue(new Error('Repository not found')),
    )
    fireEvent.change(input, { target: { value: 'https://github.com/owner/repo' } })
    fireEvent.click(submit)
    expect((await screen.findByRole('alert')).textContent).toBe('Repository not found')
    expect(onAdded).not.toHaveBeenCalled()
  })
})
