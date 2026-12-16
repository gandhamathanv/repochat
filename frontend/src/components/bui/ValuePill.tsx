/* Adapted from Beautiful UI (https://www.beautifului.dev), Copyright (c) 2026 Shane Levine, MIT License. */
import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'

export type ValuePillTone = 'neutral' | 'green' | 'orange' | 'red' | 'brand'

const TONES: Record<ValuePillTone, string> = {
  neutral: 'bg-field text-ink-2 shadow-hairline',
  green: 'bg-green-tint text-green shadow-[0_0_0_1px_color-mix(in_oklch,var(--green)_28%,transparent)]',
  orange:
    'bg-orange-tint text-orange shadow-[0_0_0_1px_color-mix(in_oklch,var(--orange)_28%,transparent)]',
  red: 'bg-red-tint text-red shadow-[0_0_0_1px_color-mix(in_oklch,var(--red)_28%,transparent)]',
  brand:
    'bg-brand-tint text-brand-ink shadow-[0_0_0_1px_color-mix(in_oklch,var(--brand)_28%,transparent)]',
}

/** Small inline value badge: a count, a status, a token total. */
export function ValuePill({
  children,
  tone,
  className,
}: {
  children: ReactNode
  tone: ValuePillTone
  className?: string
}) {
  return (
    <span
      className={cn(
        'inline-flex items-center rounded-full px-1.5 align-middle text-[12px] font-medium',
        TONES[tone],
        className,
      )}
    >
      {children}
    </span>
  )
}
