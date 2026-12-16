/* Adapted from Beautiful UI (https://www.beautifului.dev), Copyright (c) 2026 Shane Levine, MIT License. */
import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'

/** Shimmering label that signals work in progress. Static under reduced motion. */
export function Shimmer({ children, className }: { children: ReactNode; className?: string }) {
  return <span className={cn('bui-shimmer inline-block', className)}>{children}</span>
}
