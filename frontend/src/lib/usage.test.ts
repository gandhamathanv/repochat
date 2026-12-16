import { describe, expect, it } from 'vitest'
import { usage } from '@/test/fixtures'
import {
  describeFallback,
  estimateTokens,
  estimateLiveTotal,
  formatCompact,
  formatUsageLine,
  sumUsage,
  tokensByModel,
} from './usage'

describe('usage formatting', () => {
  it('formats the exact line with thousands separators', () => {
    expect(formatUsageLine(usage.total, false)).toBe('↑ 1,842 in · ↓ 312 out · 2,154 total')
  })

  it('estimates output at about 4 chars per token', () => {
    expect(estimateTokens('a'.repeat(400))).toBe(100)
  })

  it('estimates the live total from streamed text before the first usage event', () => {
    expect(estimateLiveTotal('a'.repeat(400), null)).toBe(100)
  })

  it('adds the known input to the output estimate once usage arrived', () => {
    expect(estimateLiveTotal('a'.repeat(400), { input: 1000, output: 0, total: 1000 })).toBe(1100)
  })

  it('formats compact token counts', () => {
    expect(formatCompact(312)).toBe('312')
    expect(formatCompact(3339)).toBe('3.3k')
    expect(formatCompact(2000)).toBe('2k')
    expect(formatCompact(1_250_000)).toBe('1.3M')
  })
})

describe('usage aggregation', () => {
  it('sums totals ignoring null usages', () => {
    expect(sumUsage([usage, null, usage])).toEqual({ input: 3684, output: 624, total: 4308 })
  })

  it('groups tokens by model', () => {
    expect(tokensByModel([usage])).toEqual({ 'gemini-3.6-flash': 120, 'gemini-3.8-flash': 2034 })
  })

  it('describes fallbacks only when a model was skipped', () => {
    expect(describeFallback(usage.steps[0]!)).toBeNull()
    expect(describeFallback(usage.steps[1]!)).toBe(
      'gemini-3.6-flash rate-limited → gemini-3.8-flash',
    )
  })
})
