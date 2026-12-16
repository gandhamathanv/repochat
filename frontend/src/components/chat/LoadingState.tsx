/* Adapted from Beautiful UI (https://www.beautifului.dev), Copyright (c) 2026 Shane Levine, MIT License. */
import { useElapsed } from '@/hooks/useElapsed'

/** 3x3 pixel grid; the delays form a chevron wavefront sweeping to the right. */
const CELL_DELAYS_MS = [90, 180, 270, 0, 90, 180, 90, 180, 270]

interface LoadingStateProps {
  /** What is happening right now, e.g. "Searching the code". */
  label: string
}

/** Pixel-grid loader with a shimmering label and a live elapsed timer. */
export function LoadingState({ label }: LoadingStateProps) {
  const elapsed = useElapsed()
  return (
    <div role="status" className="flex w-fit items-center gap-2.5">
      <span aria-hidden className="grid shrink-0 grid-cols-[repeat(3,4px)] gap-[1.5px]">
        {CELL_DELAYS_MS.map((delay, index) => (
          <span
            key={index}
            data-testid="loader-cell"
            className="bui-pixel size-1 rounded-[1px] bg-ink"
            style={{ '--bui-delay': `${delay}ms` } as React.CSSProperties}
          />
        ))}
      </span>
      <span className="bui-shimmer text-[13px] font-medium">{label}</span>
      <span className="font-mono text-[12px] text-ink-3 tabular-nums" data-testid="elapsed">
        {elapsed}
      </span>
    </div>
  )
}
