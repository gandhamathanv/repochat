// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ThemeToggle } from './ThemeToggle'

afterEach(cleanup)

describe('ThemeToggle', () => {
  it('calls onToggle when clicked', () => {
    const onToggle = vi.fn()
    render(<ThemeToggle theme="dark" onToggle={onToggle} />)
    fireEvent.click(screen.getByRole('button', { name: 'Toggle theme' }))
    expect(onToggle).toHaveBeenCalledOnce()
  })
})
