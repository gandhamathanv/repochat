import { useEffect, useState } from 'react'

const TICK_MS = 100
const SECONDS_PER_MINUTE = 60

/** Formats a count of tenths of a second: `0.4s`, `1m 2.5s`. */
export function formatElapsed(tenths: number): string {
  const seconds = tenths / 10
  if (seconds < SECONDS_PER_MINUTE) return `${seconds.toFixed(1)}s`
  return `${Math.floor(seconds / SECONDS_PER_MINUTE)}m ${(seconds % SECONDS_PER_MINUTE).toFixed(1)}s`
}

/** Live elapsed time since mount, ticking every 100 ms. */
export function useElapsed(): string {
  const [tenths, setTenths] = useState(0)
  useEffect(() => {
    const id = setInterval(() => setTenths((value) => value + 1), TICK_MS)
    return () => clearInterval(id)
  }, [])
  return formatElapsed(tenths)
}
