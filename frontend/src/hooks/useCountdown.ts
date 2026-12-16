import { useEffect, useState } from 'react'

/** Counts (mount-scoped: remount to restart)  whole seconds down from `seconds` to 0 (null input means no countdown). */
export function useCountdown(seconds: number | null): number {
  const [remaining, setRemaining] = useState(() => Math.ceil(seconds ?? 0))

  useEffect(() => {
    if (!seconds || seconds <= 0) return
    const timer = setInterval(() => setRemaining((value) => Math.max(0, value - 1)), 1000)
    return () => clearInterval(timer)
  }, [seconds])

  return remaining
}
