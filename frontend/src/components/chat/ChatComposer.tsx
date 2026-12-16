import {
  useId,
  useImperativeHandle,
  useLayoutEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type Ref,
} from 'react'
import { ArrowUp, Plus, Square } from 'lucide-react'
import {
  InputGroup,
  InputGroupAddon,
  InputGroupButton,
  InputGroupTextarea,
} from '@/components/ui/input-group'
import { useMentionQuery } from '@/hooks/useMentionQuery'
import { optionId, type MentionCandidate } from '@/lib/mentions'
import type { Mention } from '@/types/api'
import { MentionPopover } from './MentionPopover'

/** What a parent can ask of the composer (e.g. "Ask about this file" pins a file as a mention). */
export interface ChatComposerHandle {
  insertMention: (path: string, kind: Mention['kind']) => void
}

interface ChatComposerProps {
  streaming: boolean
  /** When set, the composer is disabled and this hint is shown as the placeholder. */
  disabledReason: string | null
  /** Files and folders of the selected repo offered after typing "@". */
  mentionCandidates?: readonly MentionCandidate[]
  onSend: (text: string, mentions: Mention[]) => void
  onStop: () => void
  /** Opens the Add repository dialog from the "+" button. */
  onAddRepository: () => void
  composerRef?: Ref<ChatComposerHandle>
}

const IME_KEY_CODE = 229

const NO_CANDIDATES: readonly MentionCandidate[] = []

export function ChatComposer({
  streaming,
  disabledReason,
  mentionCandidates = NO_CANDIDATES,
  onSend,
  onStop,
  onAddRepository,
  composerRef,
}: ChatComposerProps) {
  const mention = useMentionQuery(mentionCandidates)
  const { text } = mention
  const listId = useId()
  const box = useRef<HTMLTextAreaElement>(null)
  const [focused, setFocused] = useState(false)
  const pendingCaret = useRef<number | null>(null)
  const disabled = disabledReason !== null
  const showHint = focused && text === ''
  const canSend = !disabled && !streaming && text.trim() !== ''

  useLayoutEffect(() => {
    if (pendingCaret.current === null) return
    box.current?.setSelectionRange(pendingCaret.current, pendingCaret.current)
    pendingCaret.current = null
  }, [text])

  useImperativeHandle(
    composerRef,
    () => ({
      insertMention: (path, kind) => {
        const caret = mention.insertMention({ kind, path })
        if (caret !== null) pendingCaret.current = caret
        box.current?.focus()
      },
    }),
    [mention],
  )

  const submit = () => {
    if (!canSend) return
    onSend(text.trim(), mention.mentions)
    mention.reset()
  }

  const choose = (index: number) => {
    const caret = mention.select(mention.matches[index])
    if (caret !== null) pendingCaret.current = caret
    box.current?.focus()
  }

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.nativeEvent.isComposing || event.keyCode === IME_KEY_CODE) return
    if (mention.open) {
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault()
        mention.move(event.key === 'ArrowDown' ? 1 : -1)
        return
      }
      if ((event.key === 'Enter' && !event.shiftKey) || event.key === 'Tab') {
        event.preventDefault()
        choose(mention.active)
        return
      }
      if (event.key === 'Escape') {
        event.preventDefault()
        mention.dismiss()
        return
      }
    }
    if (event.key !== 'Enter' || event.shiftKey) return
    event.preventDefault()
    submit()
  }

  return (
    <form
      className="relative mx-auto w-full max-w-3xl px-4 pt-2 pb-4"
      onSubmit={(event) => {
        event.preventDefault()
        submit()
      }}
    >
      {mention.open && (
        <MentionPopover
          id={listId}
          matches={mention.matches}
          activeIndex={mention.active}
          onSelect={(match) => choose(mention.matches.indexOf(match))}
          onHover={mention.setActive}
          hasMore={mention.hasMore}
          onLoadMore={mention.loadMore}
        />
      )}
      <InputGroup className="rounded-[22px] border-transparent bg-surface shadow-raised dark:bg-surface">
        <InputGroupTextarea
          ref={box}
          aria-label="Message"
          role="combobox"
          aria-autocomplete="list"
          aria-haspopup="listbox"
          aria-expanded={mention.open}
          aria-controls={mention.open ? listId : undefined}
          aria-activedescendant={mention.open ? optionId(listId, mention.active) : undefined}
          value={text}
          onChange={(event) => mention.change(event.target.value, event.target.selectionStart)}
          onSelect={(event) => mention.moveCaret(event.currentTarget.selectionStart)}
          onKeyDown={onKeyDown}
          onFocus={() => setFocused(true)}
          onBlur={() => setFocused(false)}
          disabled={disabled}
          placeholder={disabledReason ?? 'Ask a question about the code…'}
          rows={1}
          className="max-h-40 min-h-11 px-4 pt-3"
        />
        <InputGroupAddon align="block-end" className="justify-between px-3 pb-3">
          <div className="flex items-center gap-2">
            <InputGroupButton
              type="button"
              size="icon-sm"
              variant="outline"
              className="rounded-full"
              onClick={onAddRepository}
              aria-label="Add repository"
            >
              <Plus />
            </InputGroupButton>
            {showHint && (
              <span className="hidden text-xs text-ink-3 sm:inline">
                Enter to send, Shift+Enter for a new line, @ to mention a file
              </span>
            )}
          </div>
          {streaming ? (
            <InputGroupButton
              type="button"
              size="icon-sm"
              variant="default"
              className="rounded-full"
              onClick={onStop}
              aria-label="Stop generating"
            >
              <Square />
            </InputGroupButton>
          ) : (
            <InputGroupButton
              type="submit"
              size="icon-sm"
              variant="default"
              className="rounded-full"
              disabled={!canSend}
              aria-label="Send message"
            >
              <ArrowUp />
            </InputGroupButton>
          )}
        </InputGroupAddon>
      </InputGroup>
    </form>
  )
}
