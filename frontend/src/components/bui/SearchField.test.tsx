// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { SearchEmpty, SearchField } from './SearchField'

afterEach(cleanup)

describe('SearchField', () => {
  it('is a labelled search input that reports typing', () => {
    const onChange = vi.fn()
    render(<SearchField aria-label="Find" value="" onChange={onChange} />)
    const input = screen.getByRole('searchbox', { name: 'Find' })
    fireEvent.change(input, { target: { value: 'x' } })
    expect(onChange).toHaveBeenCalledOnce()
  })

  it('can render as a plain text field', () => {
    render(<SearchField type="text" aria-label="Url" readOnly value="" />)
    expect(screen.getByRole('textbox', { name: 'Url' })).toBeTruthy()
  })
})

describe('SearchEmpty', () => {
  it('announces that nothing matches', () => {
    render(<SearchEmpty />)
    expect(screen.getByRole('status').textContent).toBe('No files match')
  })
})
