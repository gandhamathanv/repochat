/* Adapted from Beautiful UI (https://www.beautifului.dev), Copyright (c) 2026 Shane Levine, MIT License. */
import { useRef, useState, type ReactNode } from 'react'
import { cn } from '@/lib/utils'

interface GlideMenuProps {
  children: ReactNode
  className?: string
  /** CSS selector that marks the rows the highlight can glide to. */
  rowSelector?: string
}

interface Box {
  top: number
  height: number
}

/** A single hover layer that glides between interactive rows (mouse and keyboard focus). */
export function GlideMenu({ children, className, rowSelector = '[data-menu-row]' }: GlideMenuProps) {
  const ref = useRef<HTMLDivElement>(null)
  const [box, setBox] = useState<Box | null>(null)
  const [visible, setVisible] = useState(false)

  const moveTo = (target: EventTarget) => {
    const container = ref.current
    if (!(target instanceof Element) || !container) return
    const row = target.closest(rowSelector)
    if (!(row instanceof HTMLElement) || !container.contains(row)) return
    const containerRect = container.getBoundingClientRect()
    const rowRect = row.getBoundingClientRect()
    setBox({ top: rowRect.top - containerRect.top, height: rowRect.height })
    setVisible(true)
  }

  return (
    <div
      ref={ref}
      onMouseOver={(event) => moveTo(event.target)}
      onMouseLeave={() => setVisible(false)}
      onFocusCapture={(event) => moveTo(event.target)}
      onBlurCapture={(event) => {
        if (!ref.current?.contains(event.relatedTarget as Node | null)) setVisible(false)
      }}
      className={cn('relative', className)}
    >
      <span
        aria-hidden
        data-testid="glide-highlight"
        className="pointer-events-none absolute inset-x-0 rounded-control bg-hover motion-safe:transition-[top,height,opacity] motion-safe:duration-200"
        style={{ top: box?.top ?? 0, height: box?.height ?? 0, opacity: box && visible ? 1 : 0 }}
      />
      {children}
    </div>
  )
}
