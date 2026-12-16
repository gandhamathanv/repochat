/* Adapted from Beautiful UI (https://www.beautifului.dev), Copyright (c) 2026 Shane Levine, MIT License. */
import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'

/** A small solid tile holding a short glyph, e.g. a file-type label. */
export function Monogram({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <span
      aria-hidden
      className={cn(
        'flex size-4 shrink-0 items-center justify-center rounded-full bg-ink-2 text-[8px] leading-none font-semibold text-surface',
        className,
      )}
    >
      {children}
    </span>
  )
}

/** Inline reference to an entity (here, a cited file): monogram plus name in a soft pill. */
export function EntityChip({
  name,
  monogram,
  className,
}: {
  name: string
  monogram: string
  className?: string
}) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded-full bg-field py-px pr-1.5 pl-[3px] align-middle shadow-hairline',
        className,
      )}
    >
      <Monogram>{monogram}</Monogram>
      <span className="text-[12px] font-medium text-ink">{name}</span>
    </span>
  )
}
