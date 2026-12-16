import { describe, expect, it } from 'vitest'
import { usage } from '@/test/fixtures'
import { buildTraceSteps, formatSeconds } from './trace'

const timings = { rewrite: 300, retrieve: 40, generate: 1500, total: 1900 }
const withoutRewrite = { ...usage, steps: usage.steps.filter((step) => step.step === 'answer') }

describe('buildTraceSteps', () => {
  it('includes the rewrite step only when usage reports one', () => {
    expect(buildTraceSteps(usage, timings, 2).map((step) => step.id)).toEqual([
      'rewrite',
      'retrieve',
      'generate',
    ])
    expect(buildTraceSteps(withoutRewrite, timings, 2).map((step) => step.id)).toEqual([
      'retrieve',
      'generate',
    ])
  })

  it('describes each step from sources, models and timings', () => {
    const steps = buildTraceSteps(usage, timings, 1)
    expect(steps.map((step) => step.detail)).toEqual([
      'gemini-3.6-flash · 0.3s',
      '1 source · 0.0s',
      'gemini-3.8-flash · 1.5s',
    ])
  })

  it('omits times that the server did not report', () => {
    const steps = buildTraceSteps(null, {}, 3)
    expect(steps.map((step) => step.detail)).toEqual(['3 sources'])
  })
})

describe('formatSeconds', () => {
  it('formats milliseconds as one-decimal seconds', () => {
    expect(formatSeconds(2140)).toBe('2.1s')
  })

  it('shows a refused turn as a search with no match and never a generate step', () => {
    const steps = buildTraceSteps(null, { retrieve: 200, total: 250 }, 0, true)
    expect(steps).toEqual([
      { id: 'retrieve', label: 'Searched the code', detail: 'no matching code · 0.2s' },
    ])
    expect(JSON.stringify(steps)).not.toContain('model')
  })

  it('drops the generate step when usage has no answer step', () => {
    const steps = buildTraceSteps(null, { retrieve: 200 }, 2)
    expect(steps.map((step) => step.id)).toEqual(['retrieve'])
    expect(steps[0].detail).toBe('2 sources · 0.2s')
  })
})
