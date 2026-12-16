/* Adapted from Beautiful UI Task Rows (https://www.beautifului.dev), Copyright (c) 2026 Shane Levine, MIT License. */
import { Check } from 'lucide-react'
import { Shimmer } from '@/components/bui/Shimmer'
import type { StageRow } from '@/lib/ingestStages'
import { cn } from '@/lib/utils'

interface TaskRowsProps {
  rows: readonly StageRow[]
  /** Shown next to the active row, e.g. the overall percentage. */
  activeDetail?: string
  className?: string
}

/** Vertical step list: done (green check), active (shimmering label), pending (hollow dot). */
export function TaskRows({ rows, activeDetail, className }: TaskRowsProps) {
  return (
    <ol aria-label="Indexing progress" className={cn('flex flex-col gap-1', className)}>
      {rows.map((row) => (
        <li
          key={row.id}
          data-state={row.state}
          aria-current={row.state === 'active' ? 'step' : undefined}
          className="flex items-center gap-2 text-xs"
        >
          <span
            aria-hidden="true"
            className={cn(
              'flex size-4 shrink-0 items-center justify-center rounded-full',
              row.state === 'done' && 'bg-green-tint text-green',
              row.state === 'active' && 'bg-brand-tint',
              row.state === 'pending' && 'border border-line-strong',
            )}
          >
            {row.state === 'done' && <Check className="size-3" />}
            {row.state === 'active' && <span className="size-1.5 rounded-full bg-brand" />}
          </span>
          {row.state === 'active' ? (
            <Shimmer className="font-medium">{row.label}</Shimmer>
          ) : (
            <span className={row.state === 'done' ? 'text-ink-2' : 'text-ink-3'}>{row.label}</span>
          )}
          <span className="sr-only">{row.state}</span>
          {row.state === 'active' && activeDetail && (
            <span className="ml-auto text-ink-3 tabular-nums">{activeDetail}</span>
          )}
        </li>
      ))}
    </ol>
  )
}
