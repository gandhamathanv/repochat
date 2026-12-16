import { File, Folder, RotateCw } from 'lucide-react'
import { useState } from 'react'
import { Badge } from '@/components/ui/badge'
import { Bubble, BubbleContent } from '@/components/ui/bubble'
import { Button } from '@/components/ui/button'
import { Message, MessageContent } from '@/components/ui/message'
import { useCountdown } from '@/hooks/useCountdown'
import type { ChatTurn } from '@/hooks/useChat'
import type { Source } from '@/types/api'
import { EXAMPLE_QUESTIONS } from '@/lib/examples'
import { AnswerActions } from './AnswerActions'
import { ExampleQuestions } from './ExampleQuestions'
import { LoadingState } from './LoadingState'
import { MarkdownAnswer } from './MarkdownAnswer'
import { SourceCards } from './SourceCards'
import { ThinkingTrace } from './ThinkingTrace'
import { UsageChip } from './UsageChip'

interface ChatMessageProps {
  turn: ChatTurn
  /** Only the most recent assistant message offers Retry. */
  canRetry: boolean
  onOpenSource: (source: Source, turnSources: readonly Source[]) => void
  onRetry: () => void
  /** Sends a suggested question (used under refusals). */
  onAsk: (question: string) => void
  canAsk: boolean
}

export function ChatMessage({
  turn,
  canRetry,
  onOpenSource,
  onRetry,
  onAsk,
  canAsk,
}: ChatMessageProps) {
  if (turn.role === 'user') {
    return (
      <Message align="end">
        <MessageContent>
          <Bubble align="end" variant="secondary">
            <BubbleContent className="rounded-2xl px-3 py-2 text-sm whitespace-pre-wrap">
              {turn.content}
            </BubbleContent>
          </Bubble>
          {turn.mentions.length > 0 && (
            <ul
              aria-label="Mentioned files and folders"
              className="flex flex-wrap justify-end gap-1"
            >
              {turn.mentions.map((mention) => (
                <li key={`${mention.kind}:${mention.path}`}>
                  <Badge variant="outline" className="font-mono">
                    {mention.kind === 'folder' ? <Folder aria-hidden /> : <File aria-hidden />}
                    <span className="sr-only">
                      {mention.kind === 'folder' ? 'Folder' : 'File'}{' '}
                    </span>
                    {mention.path}
                  </Badge>
                </li>
              ))}
            </ul>
          )}
        </MessageContent>
      </Message>
    )
  }
  return (
    <AssistantMessage
      turn={turn}
      canRetry={canRetry}
      onOpenSource={onOpenSource}
      onRetry={onRetry}
      onAsk={onAsk}
      canAsk={canAsk}
    />
  )
}

const REFUSAL_EXAMPLE_COUNT = 2

function AssistantMessage({
  turn,
  canRetry,
  onOpenSource,
  onRetry,
  onAsk,
  canAsk,
}: ChatMessageProps) {
  const [sourcesExpanded, setSourcesExpanded] = useState(false)
  const streaming = turn.status === 'streaming'
  const waiting = streaming && turn.content === ''
  const done = turn.status === 'complete'
  const loadingLabel = turn.sources.length > 0 ? 'Writing the answer' : 'Searching the code'

  return (
    <Message>
      <MessageContent>
        {done && turn.timings && (
          <ThinkingTrace
            usage={turn.usage}
            timings={turn.timings}
            sourceCount={turn.sources.length}
            refused={turn.refused}
          />
        )}
        {turn.refused ? (
          <div className="flex flex-col gap-2">
            <p
              role="note"
              className="rounded-card border border-dashed border-line-strong bg-inset px-3 py-2 text-sm text-ink-2"
            >
              {turn.content}
            </p>
            <p className="px-0.5 text-[13px] text-ink-2">
              Try naming a file with @ or ask about a function or endpoint.
            </p>
            <ExampleQuestions
              questions={EXAMPLE_QUESTIONS.slice(0, REFUSAL_EXAMPLE_COUNT)}
              onAsk={onAsk}
              canAsk={canAsk}
            />
          </div>
        ) : (
          <div aria-live="polite" aria-busy={streaming}>
            {waiting ? (
              <LoadingState label={loadingLabel} />
            ) : (
              <MarkdownAnswer
                content={turn.content}
                sources={turn.sources}
                streaming={streaming}
                onOpenSource={onOpenSource}
              />
            )}
          </div>
        )}
        {turn.error && (
          <ErrorNotice
            message={turn.error.message}
            retryAfter={turn.error.retryAfter}
            onRetry={canRetry ? onRetry : null}
          />
        )}
        {!turn.refused && !streaming && (
          <SourceCards
            sources={turn.sources}
            expanded={sourcesExpanded}
            onToggleExpanded={() => setSourcesExpanded((value) => !value)}
            onOpen={(source) => onOpenSource(source, turn.sources)}
          />
        )}
        {!streaming && (
          <AnswerActions
            content={turn.content}
            sources={turn.refused ? [] : turn.sources}
            sourcesExpanded={sourcesExpanded}
            onToggleSources={() => setSourcesExpanded((value) => !value)}
            onRegenerate={canRetry && !turn.error ? onRetry : null}
          >
            <UsageChip usage={turn.usage} streaming={false} content={turn.content} />
          </AnswerActions>
        )}
        {streaming && (
          <div>
            <UsageChip usage={turn.usage} streaming content={turn.content} />
          </div>
        )}
      </MessageContent>
    </Message>
  )
}

interface ErrorNoticeProps {
  message: string
  retryAfter: number | null
  onRetry: (() => void) | null
}

function ErrorNotice({ message, retryAfter, onRetry }: ErrorNoticeProps) {
  const remaining = useCountdown(retryAfter)
  const waiting = remaining > 0
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center gap-2 rounded-card bg-red-tint px-3 py-2 text-sm text-red"
    >
      <span>{message}</span>
      {onRetry && (
        <Button size="sm" variant="outline" onClick={onRetry} disabled={waiting}>
          <RotateCw /> {waiting ? `Retry in ${remaining}s` : 'Retry'}
        </Button>
      )}
    </div>
  )
}
