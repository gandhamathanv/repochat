/* Adapted from Beautiful UI Search (https://www.beautifului.dev), Copyright (c) 2026 Shane Levine, MIT License. */
import type { ComponentProps } from 'react'
import { Search, type LucideIcon } from 'lucide-react'
import { cn } from '@/lib/utils'

interface SearchFieldProps extends Omit<ComponentProps<'input'>, 'type'> {
  icon?: LucideIcon
  type?: 'search' | 'text' | 'url'
}

/** Field-surface input with a leading icon (a magnifier by default). */
export function SearchField({
  icon: Icon = Search,
  type = 'search',
  className,
  ...props
}: SearchFieldProps) {
  return (
    <div className="relative">
      <Icon
        aria-hidden="true"
        className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-ink-4"
      />
      <input
        type={type}
        className={cn(
          'h-8 w-full min-w-0 rounded-control bg-field pr-2.5 pl-8 text-sm text-ink shadow-hairline outline-none placeholder:text-ink-3 focus-visible:ring-2 focus-visible:ring-brand aria-invalid:ring-2 aria-invalid:ring-red',
          className,
        )}
        {...props}
      />
    </div>
  )
}

/** Shown when a live filter matches nothing. */
export function SearchEmpty({ className }: { className?: string }) {
  return (
    <p role="status" className={cn('px-2 py-1 text-xs text-ink-2', className)}>
      No files match
    </p>
  )
}
