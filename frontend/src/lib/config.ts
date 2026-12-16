/** Context window (tokens) shown in the session meter. Override with VITE_CONTEXT_WINDOW. */
const DEFAULT_CONTEXT_WINDOW = 1_048_576 // matches backend CONTEXT_WINDOW_TOKENS default

const configured = Number(import.meta.env.VITE_CONTEXT_WINDOW)

export const CONTEXT_WINDOW = configured > 0 ? configured : DEFAULT_CONTEXT_WINDOW
export const POLL_INTERVAL_MS = 1500

/** Mirrors the backend's MAX_MENTIONS default; the composer stops offering mentions at this count. */
export const MAX_MENTIONS = 5
