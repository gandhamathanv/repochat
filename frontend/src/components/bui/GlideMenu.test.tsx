// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { GlideMenu } from './GlideMenu'

afterEach(cleanup)

describe('GlideMenu', () => {
  it('shows the highlight when a row is hovered and hides it on leave', () => {
    render(
      <GlideMenu>
        <button data-menu-row>First</button>
      </GlideMenu>,
    )
    const highlight = screen.getByTestId('glide-highlight')
    expect((highlight as HTMLElement).style.opacity).toBe('0')
    fireEvent.mouseOver(screen.getByText('First'))
    expect((highlight as HTMLElement).style.opacity).toBe('1')
    fireEvent.mouseLeave(highlight.parentElement as HTMLElement)
    expect((highlight as HTMLElement).style.opacity).toBe('0')
  })

  it('ignores hovering anything that is not a row', () => {
    render(
      <GlideMenu>
        <span>Plain</span>
      </GlideMenu>,
    )
    fireEvent.mouseOver(screen.getByText('Plain'))
    expect((screen.getByTestId('glide-highlight') as HTMLElement).style.opacity).toBe('0')
  })
})
