import type { FuzzyCandidate } from '@/lib/fuzzy'
import type { Mention, RepoFile } from '@/types/api'

export interface MentionCandidate extends FuzzyCandidate {
  language: string | null
}

/** Files as listed by the API plus every folder implied by their paths. */
export function buildCandidates(files: readonly RepoFile[]): MentionCandidate[] {
  const folders = new Map<string, number>()
  for (const file of files) {
    const segments = file.path.split('/').slice(0, -1)
    for (let depth = 1; depth <= segments.length; depth++) {
      const folder = segments.slice(0, depth).join('/')
      folders.set(folder, (folders.get(folder) ?? 0) + file.chunk_count)
    }
  }
  return [
    ...Array.from(folders, ([path, chunkCount]): MentionCandidate => ({
      path,
      kind: 'folder',
      chunkCount,
      language: null,
    })),
    ...files.map((file): MentionCandidate => ({
      path: file.path,
      kind: 'file',
      chunkCount: file.chunk_count,
      language: file.language,
    })),
  ]
}

export interface MentionToken {
  /** Index of the "@" in the text. */
  start: number
  /** Text typed after the "@", up to the caret. */
  query: string
}

/** The "@token" the caret is in, if the "@" starts the text or follows whitespace. */
export function findMentionToken(text: string, caret: number): MentionToken | null {
  for (let index = caret - 1; index >= 0; index--) {
    const char = text[index] ?? ''
    if (/\s/.test(char)) return null
    if (char === '@') {
      const before = text[index - 1]
      if (before !== undefined && !/\s/.test(before)) return null
      return { start: index, query: text.slice(index + 1, caret) }
    }
  }
  return null
}

export function mentionText(candidate: Pick<Mention, 'path'>): string {
  return `@${candidate.path}`
}

/** Replaces the active token with "@path " and returns the new text and caret position. */
export function insertMention(
  text: string,
  token: MentionToken,
  caret: number,
  candidate: Mention,
): { text: string; caret: number } {
  const inserted = `${mentionText(candidate)} `
  return {
    text: text.slice(0, token.start) + inserted + text.slice(caret),
    caret: token.start + inserted.length,
  }
}

function hasMentionText(text: string, mention: Mention): boolean {
  const needle = mentionText(mention)
  let from = text.indexOf(needle)
  while (from !== -1) {
    const before = text[from - 1]
    const after = text[from + needle.length]
    const startsWord = before === undefined || /\s/.test(before)
    const endsWord = after === undefined || /\s/.test(after)
    if (startsWord && endsWord) return true
    from = text.indexOf(needle, from + 1)
  }
  return false
}

/** Mentions whose "@path" text is still in the message. */
export function pruneMentions(text: string, mentions: readonly Mention[]): Mention[] {
  return mentions.filter((mention) => hasMentionText(text, mention))
}

export function addMention(mentions: readonly Mention[], mention: Mention): Mention[] {
  const exists = mentions.some((m) => m.kind === mention.kind && m.path === mention.path)
  return exists ? [...mentions] : [...mentions, mention]
}

/** DOM id of the n-th option of a mention listbox (for aria-activedescendant). */
export function optionId(listId: string, index: number): string {
  return `${listId}-option-${index}`
}
