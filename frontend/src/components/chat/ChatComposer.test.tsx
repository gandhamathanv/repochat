// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { buildCandidates } from '@/lib/mentions'
import { createRef } from 'react'
import { ChatComposer, type ChatComposerHandle } from './ChatComposer'

afterEach(cleanup)

function setup(props: Partial<React.ComponentProps<typeof ChatComposer>> = {}) {
  const onSend = vi.fn()
  const onStop = vi.fn()
  const onAddRepository = vi.fn()
  render(
    <ChatComposer
      streaming={false}
      disabledReason={null}
      onSend={onSend}
      onStop={onStop}
      onAddRepository={onAddRepository}
      {...props}
    />,
  )
  return {
    onSend,
    onStop,
    onAddRepository,
    box: screen.getByLabelText('Message') as HTMLTextAreaElement,
  }
}

describe('ChatComposer', () => {
  it('sends on Enter and clears the box', () => {
    const { onSend, box } = setup()
    fireEvent.change(box, { target: { value: ' hello ' } })
    fireEvent.keyDown(box, { key: 'Enter' })
    expect(onSend).toHaveBeenCalledWith('hello', [])
    expect(box.value).toBe('')
  })

  it('does not send on Shift+Enter', () => {
    const { onSend, box } = setup()
    fireEvent.change(box, { target: { value: 'a' } })
    fireEvent.keyDown(box, { key: 'Enter', shiftKey: true })
    expect(onSend).not.toHaveBeenCalled()
  })

  it('does not send while an IME composition is active', () => {
    const { onSend, box } = setup()
    fireEvent.change(box, { target: { value: 'にほん' } })
    fireEvent.keyDown(box, { key: 'Enter', isComposing: true })
    fireEvent.keyDown(box, { key: 'Enter', keyCode: 229 })
    expect(onSend).not.toHaveBeenCalled()
  })

  it('ignores empty input', () => {
    const { onSend, box } = setup()
    fireEvent.keyDown(box, { key: 'Enter' })
    expect(onSend).not.toHaveBeenCalled()
  })

  it('shows Stop while streaming and calls onStop', () => {
    const { onStop } = setup({ streaming: true })
    fireEvent.click(screen.getByLabelText('Stop generating'))
    expect(onStop).toHaveBeenCalled()
  })

  it('opens Add repository from the plus button', () => {
    const { onAddRepository } = setup()
    fireEvent.click(screen.getByLabelText('Add repository'))
    expect(onAddRepository).toHaveBeenCalled()
  })

  it('is disabled with the hint as placeholder', () => {
    const { box } = setup({ disabledReason: 'Still indexing this repository…' })
    expect(box.disabled).toBe(true)
    expect(box.placeholder).toBe('Still indexing this repository…')
  })

  describe('@ mentions', () => {
    const candidates = buildCandidates([
      { path: 'api/tokens.py', language: 'python', chunk_count: 5 },
      { path: 'api/users.py', language: 'python', chunk_count: 2 },
      { path: 'README.md', language: 'markdown', chunk_count: 1 },
    ])

    function typeAt(box: HTMLTextAreaElement, value: string) {
      fireEvent.change(box, { target: { value } })
    }

    it('opens a listbox of 5 at most and filters while typing', () => {
      const { box } = setup({ mentionCandidates: candidates })
      expect(screen.queryByRole('listbox')).toBeNull()
      typeAt(box, '@')
      expect(screen.getAllByRole('option').length).toBeLessThanOrEqual(5)
      expect(box.getAttribute('aria-expanded')).toBe('true')
      typeAt(box, '@tok')
      const options = screen.getAllByRole('option')
      expect(options).toHaveLength(1)
      expect(options[0]?.textContent).toContain('api/tokens.py')
      expect(box.getAttribute('aria-activedescendant')).toBe(options[0]?.id)
    })

    it('shows the search hint footer in the dropdown', () => {
      const { box } = setup({ mentionCandidates: candidates })
      typeAt(box, '@')
      expect(screen.getByText('Type to search files')).toBeTruthy()
    })

    it('does not open for an email-like @', () => {
      const { box } = setup({ mentionCandidates: candidates })
      typeAt(box, 'mail me a@tok')
      expect(screen.queryByRole('listbox')).toBeNull()
    })

    it('moves with the arrow keys and selects with Enter, inserting @path', () => {
      const { box, onSend } = setup({ mentionCandidates: candidates })
      typeAt(box, 'see @api')
      expect(screen.getAllByRole('option')).toHaveLength(3)
      fireEvent.keyDown(box, { key: 'ArrowDown' })
      expect(screen.getAllByRole('option')[1]?.getAttribute('aria-selected')).toBe('true')
      fireEvent.keyDown(box, { key: 'ArrowUp' })
      fireEvent.keyDown(box, { key: 'ArrowUp' })
      expect(screen.getAllByRole('option')[2]?.getAttribute('aria-selected')).toBe('true')
      fireEvent.keyDown(box, { key: 'ArrowDown' })
      fireEvent.keyDown(box, { key: 'Enter' })
      expect(box.value).toBe('see @api ')
      expect(screen.queryByRole('listbox')).toBeNull()
      expect(onSend).not.toHaveBeenCalled()
    })

    it('selects with Tab', () => {
      const { box } = setup({ mentionCandidates: candidates })
      typeAt(box, '@read')
      fireEvent.keyDown(box, { key: 'Tab' })
      expect(box.value).toBe('@README.md ')
    })

    it('closes on Escape without changing the text and Enter then sends', () => {
      const { box, onSend } = setup({ mentionCandidates: candidates })
      typeAt(box, '@tok')
      fireEvent.keyDown(box, { key: 'Escape' })
      expect(screen.queryByRole('listbox')).toBeNull()
      expect(box.value).toBe('@tok')
      fireEvent.keyDown(box, { key: 'Enter' })
      expect(onSend).toHaveBeenCalledWith('@tok', [])
    })

    it('selects an option by mouse', () => {
      const { box } = setup({ mentionCandidates: candidates })
      typeAt(box, '@users')
      fireEvent.mouseDown(screen.getByRole('option'))
      expect(box.value).toBe('@api/users.py ')
    })

    it('does not select while an IME composition is active', () => {
      const { box } = setup({ mentionCandidates: candidates })
      typeAt(box, '@tok')
      fireEvent.keyDown(box, { key: 'Enter', isComposing: true })
      expect(box.value).toBe('@tok')
    })

    it('sends the chosen mentions and clears them', () => {
      const { box, onSend } = setup({ mentionCandidates: candidates })
      typeAt(box, 'why @tok')
      fireEvent.keyDown(box, { key: 'Enter' })
      typeAt(box, box.value + 'fails? @api')
      fireEvent.keyDown(box, { key: 'Tab' })
      fireEvent.keyDown(box, { key: 'Enter' })
      expect(onSend).toHaveBeenCalledWith('why @api/tokens.py fails? @api', [
        { kind: 'file', path: 'api/tokens.py' },
        { kind: 'folder', path: 'api' },
      ])
      expect(box.value).toBe('')
      typeAt(box, 'plain')
      fireEvent.keyDown(box, { key: 'Enter' })
      expect(onSend).toHaveBeenLastCalledWith('plain', [])
    })

    it('drops a mention whose text was deleted', () => {
      const { box, onSend } = setup({ mentionCandidates: candidates })
      typeAt(box, '@read')
      fireEvent.keyDown(box, { key: 'Tab' })
      typeAt(box, 'hello')
      fireEvent.keyDown(box, { key: 'Enter' })
      expect(onSend).toHaveBeenCalledWith('hello', [])
    })

    describe('paging', () => {
      const many = buildCandidates(
        Array.from({ length: 12 }, (_, i) => ({
          path: `src/file${String(i).padStart(2, '0')}.py`,
          language: 'python',
          chunk_count: 1,
        })),
      )

      it('grows by 5 when ArrowDown passes the last visible match, up to the total', () => {
        const { box } = setup({ mentionCandidates: many })
        typeAt(box, '@file')
        expect(screen.getAllByRole('option')).toHaveLength(5)
        expect(screen.getByText('↓ more…')).toBeTruthy()
        for (let i = 0; i < 5; i++) fireEvent.keyDown(box, { key: 'ArrowDown' })
        expect(screen.getAllByRole('option')).toHaveLength(10)
        expect(screen.getAllByRole('option')[5]?.getAttribute('aria-selected')).toBe('true')
        for (let i = 0; i < 5; i++) fireEvent.keyDown(box, { key: 'ArrowDown' })
        expect(screen.getAllByRole('option')).toHaveLength(12)
        expect(screen.queryByText('↓ more…')).toBeNull()
      })

      it('wraps around instead of growing once every match is visible', () => {
        const { box } = setup({ mentionCandidates: many })
        typeAt(box, '@file')
        fireEvent.keyDown(box, { key: 'ArrowUp' })
        expect(screen.getAllByRole('option')[4]?.getAttribute('aria-selected')).toBe('true')
        expect(screen.getAllByRole('option')).toHaveLength(5)
      })

      it('resets to 5 when the query changes', () => {
        const { box } = setup({ mentionCandidates: many })
        typeAt(box, '@file')
        for (let i = 0; i < 5; i++) fireEvent.keyDown(box, { key: 'ArrowDown' })
        expect(screen.getAllByRole('option')).toHaveLength(10)
        typeAt(box, '@fil')
        expect(screen.getAllByRole('option')).toHaveLength(5)
        typeAt(box, '@file')
        expect(screen.getAllByRole('option')).toHaveLength(5)
      })

      it('loads more from the "more" row and when scrolled to the bottom', () => {
        const { box } = setup({ mentionCandidates: many })
        typeAt(box, '@file')
        fireEvent.mouseDown(screen.getByText('↓ more…'))
        expect(screen.getAllByRole('option')).toHaveLength(10)
        const list = screen.getByRole('listbox')
        Object.defineProperties(list, {
          scrollHeight: { value: 300, configurable: true },
          clientHeight: { value: 200, configurable: true },
          scrollTop: { value: 100, configurable: true },
        })
        fireEvent.scroll(list)
        expect(screen.getAllByRole('option')).toHaveLength(12)
      })
    })

    describe('insertMention handle', () => {
      function withHandle(initial = '') {
        const ref = createRef<ChatComposerHandle>()
        const view = setup({ composerRef: ref, mentionCandidates: candidates })
        if (initial) typeAt(view.box, initial)
        return { ...view, ref }
      }

      it('appends @path and sends it as a file mention', () => {
        const { box, ref, onSend } = withHandle('explain')
        act(() => ref.current?.insertMention('api/tokens.py', 'file'))
        expect(box.value).toBe('explain @api/tokens.py ')
        fireEvent.keyDown(box, { key: 'Enter' })
        expect(onSend).toHaveBeenCalledWith('explain @api/tokens.py', [
          { kind: 'file', path: 'api/tokens.py' },
        ])
      })

      it('does not duplicate a file that is already mentioned', () => {
        const { box, ref } = withHandle()
        act(() => ref.current?.insertMention('api/tokens.py', 'file'))
        act(() => ref.current?.insertMention('api/tokens.py', 'file'))
        expect(box.value).toBe('@api/tokens.py ')
      })
    })
  })

  it('shows the key hint only while the composer is empty and focused', () => {
    const { box } = setup()
    const hint = () => screen.queryByText(/Enter to send/)
    expect(hint()).toBeNull()
    fireEvent.focus(box)
    expect(hint()).not.toBeNull()
    fireEvent.change(box, { target: { value: 'hi' } })
    expect(hint()).toBeNull()
    fireEvent.change(box, { target: { value: '' } })
    expect(hint()).not.toBeNull()
    fireEvent.blur(box)
    expect(hint()).toBeNull()
  })
})
