const MAX_LABEL_LENGTH = 3
const FALLBACK_LABEL = 'FILE'

/** Short upper-case file-type label for a path: `app/main.py` -> `PY`. */
export function fileTypeLabel(path: string): string {
  const name = path.slice(path.lastIndexOf('/') + 1)
  const dot = name.lastIndexOf('.')
  if (dot <= 0 || dot === name.length - 1) return FALLBACK_LABEL
  return name.slice(dot + 1, dot + 1 + MAX_LABEL_LENGTH).toUpperCase()
}

/** Last path segment: `app/api/users.py` -> `users.py`. */
export function fileName(path: string): string {
  return path.slice(path.lastIndexOf('/') + 1)
}
