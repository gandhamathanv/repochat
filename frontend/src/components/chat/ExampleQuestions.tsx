interface ExampleQuestionsProps {
  questions: readonly string[]
  onAsk: (question: string) => void
  /** Rows are disabled when the repo cannot be queried. */
  canAsk: boolean
  className?: string
}

/** Clickable example-question rows; each sends its question when clicked. */
export function ExampleQuestions({ questions, onAsk, canAsk, className }: ExampleQuestionsProps) {
  return (
    <ul className={`flex flex-col divide-y divide-line ${className ?? ''}`}>
      {questions.map((question) => (
        <li key={question}>
          <button
            type="button"
            disabled={!canAsk}
            onClick={() => onAsk(question)}
            className="flex w-full items-center gap-3 rounded-control px-2 py-2.5 text-left text-sm text-ink-2 outline-none transition-colors hover:bg-hover hover:text-ink focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50"
          >
            <span aria-hidden className="font-mono text-ink-3">
              ↵
            </span>
            {question}
          </button>
        </li>
      ))}
    </ul>
  )
}
