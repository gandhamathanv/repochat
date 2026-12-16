import { useCallback, useMemo, useState } from 'react'
import { DEFAULT_MATCH_LIMIT, fuzzyRank, type FuzzyMatch } from '@/lib/fuzzy'
import {
  addMention,
  findMentionToken,
  insertMention as insertMentionToken,
  mentionText,
  pruneMentions,
  type MentionCandidate,
} from '@/lib/mentions'
import { MAX_MENTIONS } from '@/lib/config'
import type { Mention } from '@/types/api'

const MATCH_PAGE_SIZE = 5
const FIRST_PAGE = { queryKey: null, count: DEFAULT_MATCH_LIMIT }

/**
 * Composer text plus the "@" mention state: the token under the caret, its fuzzy matches, the
 * highlighted match and the mentions chosen so far (dropped when their "@path" text is deleted).
 * Matches are ranked once per query; the list shows the first `DEFAULT_MATCH_LIMIT` and grows by
 * `MATCH_PAGE_SIZE` each time the user moves past its end, until every match is visible.
 */
export function useMentionQuery(candidates: readonly MentionCandidate[]) {
  const [text, setText] = useState('')
  const [caret, setCaret] = useState(0)
  const [mentions, setMentions] = useState<Mention[]>([])
  const [activeIndex, setActiveIndex] = useState(0)
  const [dismissedStart, setDismissedStart] = useState<number | null>(null)
  const [paging, setPaging] = useState<{ queryKey: string | null; count: number }>(FIRST_PAGE)

  const token = useMemo(() => findMentionToken(text, caret), [text, caret])
  const allMatches: FuzzyMatch<MentionCandidate>[] = useMemo(() => {
    if (!token || token.start === dismissedStart || mentions.length >= MAX_MENTIONS) return []
    return fuzzyRank(candidates, token.query)
  }, [candidates, token, dismissedStart, mentions.length])
  const queryKey = token ? `${token.start}:${token.query}` : null
  const visibleCount =
    queryKey !== null && paging.queryKey === queryKey ? paging.count : DEFAULT_MATCH_LIMIT
  const matches = useMemo(() => allMatches.slice(0, visibleCount), [allMatches, visibleCount])
  const hasMore = allMatches.length > visibleCount
  const open = matches.length > 0
  const active = Math.min(activeIndex, Math.max(matches.length - 1, 0))

  const change = useCallback((value: string, nextCaret: number) => {
    setText(value)
    setCaret(nextCaret)
    setMentions((current) => pruneMentions(value, current))
    setActiveIndex(0)
    setPaging(FIRST_PAGE)
    if (!findMentionToken(value, nextCaret)) setDismissedStart(null)
  }, [])

  const moveCaret = useCallback((nextCaret: number) => setCaret(nextCaret), [])

  const setActive = setActiveIndex

  const loadMore = useCallback(() => {
    if (!hasMore || queryKey === null) return
    setPaging({ queryKey, count: visibleCount + MATCH_PAGE_SIZE })
  }, [hasMore, queryKey, visibleCount])

  const move = useCallback(
    (step: 1 | -1) => {
      if (matches.length === 0) return
      const current = Math.min(activeIndex, matches.length - 1)
      if (step === 1 && current === matches.length - 1 && hasMore) {
        loadMore()
        setActiveIndex(current + 1)
        return
      }
      setActiveIndex((current + step + matches.length) % matches.length)
    },
    [activeIndex, matches.length, hasMore, loadMore],
  )

  /** Inserts the chosen match; returns the caret position to restore, or null if nothing to pick. */
  const select = useCallback(
    (match: FuzzyMatch<MentionCandidate> | undefined): number | null => {
      if (!token || !match) return null
      const mention: Mention = { kind: match.item.kind, path: match.item.path }
      const next = insertMentionToken(text, token, caret, mention)
      setText(next.text)
      setCaret(next.caret)
      setMentions((current) => addMention(pruneMentions(next.text, current), mention))
      setActiveIndex(0)
      setPaging(FIRST_PAGE)
      return next.caret
    },
    [token, text, caret],
  )

  /**
   * Appends "@path " to the message as a chosen mention (used by "Ask about this file").
   * Returns the new caret position, or null when nothing changed (already mentioned, or the
   * mention limit is reached).
   */
  const insertMention = useCallback(
    (mention: Mention): number | null => {
      const already = mentions.some((m) => m.kind === mention.kind && m.path === mention.path)
      if (already || mentions.length >= MAX_MENTIONS) return null
      const separator = text === '' || /\s$/.test(text) ? '' : ' '
      const next = `${text}${separator}${mentionText(mention)} `
      setText(next)
      setCaret(next.length)
      setMentions((current) => addMention(pruneMentions(next, current), mention))
      setActiveIndex(0)
      setDismissedStart(null)
      return next.length
    },
    [mentions, text],
  )

  const dismiss = useCallback(() => {
    if (token) setDismissedStart(token.start)
  }, [token])

  const reset = useCallback(() => {
    setText('')
    setCaret(0)
    setMentions([])
    setActiveIndex(0)
    setPaging(FIRST_PAGE)
    setDismissedStart(null)
  }, [])

  return {
    text,
    mentions,
    matches,
    hasMore,
    open,
    active,
    change,
    moveCaret,
    move,
    loadMore,
    insertMention,
    setActive,
    select,
    dismiss,
    reset,
  }
}
