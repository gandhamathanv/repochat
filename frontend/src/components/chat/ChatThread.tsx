import {
  MessageScroller,
  MessageScrollerButton,
  MessageScrollerContent,
  MessageScrollerItem,
  MessageScrollerProvider,
  MessageScrollerViewport,
} from '@/components/ui/message-scroller'
import { EXAMPLE_QUESTIONS } from '@/lib/examples'
import type { ChatTurn } from '@/hooks/useChat'
import type { Source } from '@/types/api'
import { ChatMessage } from './ChatMessage'
import { ExampleQuestions } from './ExampleQuestions'

interface ChatThreadProps {
  turns: readonly ChatTurn[]
  onAsk: (question: string) => void
  onOpenSource: (source: Source, turnSources: readonly Source[]) => void
  onRetry: () => void
  /** Example questions are disabled when the repo cannot be queried. */
  canAsk: boolean
}

export function ChatThread({ turns, onAsk, onOpenSource, onRetry, canAsk }: ChatThreadProps) {
  if (turns.length === 0) return <EmptyState onAsk={onAsk} canAsk={canAsk} />
  const lastAssistant = turns.findLastIndex((turn) => turn.role === 'assistant')
  const lastUser = turns.findLastIndex((turn) => turn.role === 'user')

  return (
    <MessageScrollerProvider>
      <MessageScroller>
        <MessageScrollerViewport>
          <MessageScrollerContent className="mx-auto w-full max-w-3xl px-4 py-6">
            {turns.map((turn, index) => (
              <MessageScrollerItem key={turn.id} scrollAnchor={index === lastUser}>
                <ChatMessage
                  turn={turn}
                  canRetry={index === lastAssistant}
                  onOpenSource={onOpenSource}
                  onRetry={onRetry}
                  onAsk={onAsk}
                  canAsk={canAsk}
                />
              </MessageScrollerItem>
            ))}
          </MessageScrollerContent>
        </MessageScrollerViewport>
        <MessageScrollerButton />
      </MessageScroller>
    </MessageScrollerProvider>
  )
}

function EmptyState({ onAsk, canAsk }: { onAsk: (question: string) => void; canAsk: boolean }) {
  return (
    <div className="flex h-full items-center justify-center px-4">
      <div className="w-full max-w-xl">
        <h2 className="text-lg font-semibold tracking-tight text-ink">Ask about this repository</h2>
        <p className="mt-1 text-sm text-ink-2">
          Answers are grounded in the code and cite the files they come from.
        </p>
        <ExampleQuestions
          questions={EXAMPLE_QUESTIONS}
          onAsk={onAsk}
          canAsk={canAsk}
          className="mt-5"
        />
      </div>
    </div>
  )
}
