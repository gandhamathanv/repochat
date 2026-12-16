/* Adapted from Beautiful UI (https://www.beautifului.dev), Copyright (c) 2026 Shane Levine, MIT License. */
import { Check, ChevronDown } from 'lucide-react'
import { useId, useState } from 'react'
import { buildTraceSteps, formatSeconds } from '@/lib/trace'
import type { TimingsMs, UsageSummary } from '@/types/api'

interface ThinkingTraceProps {
  usage: UsageSummary | null
  timings: TimingsMs
  sourceCount: number
  refused?: boolean
}

/** Collapsed-by-default trace of what the assistant did before answering. */
export function ThinkingTrace({
  usage,
  timings,
  sourceCount,
  refused = false,
}: ThinkingTraceProps) {
  const [open, setOpen] = useState(false)
  const listId = useId()
  const steps = buildTraceSteps(usage, timings, sourceCount, refused)
  const title =
    timings.total === undefined ? 'Worked' : `Worked for ${formatSeconds(timings.total)}`

  return (
    <div className="flex flex-col">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={listId}
        onClick={() => setOpen((value) => !value)}
        className="-mx-1.5 flex w-fit items-center gap-1.5 rounded-control px-1.5 py-1 text-[13px] font-medium text-ink-2 outline-none hover:bg-hover focus-visible:ring-2 focus-visible:ring-ring"
      >
        {title}
        <ChevronDown
          aria-hidden
          className={`size-3.5 text-ink-3 motion-safe:transition-transform ${open ? 'rotate-180' : ''}`}
        />
      </button>
      {open && (
        <ol id={listId} className="relative mt-1 ml-[5px] flex flex-col gap-1 pl-4">
          <span aria-hidden className="absolute top-1 bottom-1 left-[3px] w-px bg-line" />
          {steps.map((step, index) => (
            <li
              key={step.id}
              className="bui-fade-up flex items-center gap-2 px-1.5 py-0.5 text-[12.5px]"
              style={{ '--bui-delay': `${index * 60}ms` } as React.CSSProperties}
            >
              <Check aria-hidden className="size-3.5 shrink-0 text-ink-3" />
              <span className="font-medium text-ink">{step.label}</span>
              <span className="truncate text-ink-3">{step.detail}</span>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}
