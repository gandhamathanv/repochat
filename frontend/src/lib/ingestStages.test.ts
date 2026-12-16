import { describe, expect, it } from 'vitest'
import { ingestStages } from './ingestStages'

const states = (status: Parameters<typeof ingestStages>[0]) =>
  ingestStages(status).map((row) => row.state)

describe('ingestStages', () => {
  it('lists Fetch, Parse, Embed, Ready in order', () => {
    expect(ingestStages('queued').map((row) => row.label)).toEqual([
      'Fetch',
      'Parse',
      'Embed',
      'Ready',
    ])
  })

  it('has nothing started while queued', () => {
    expect(states('queued')).toEqual(['pending', 'pending', 'pending', 'pending'])
  })

  it('marks earlier stages done and the current one active', () => {
    expect(states('fetching')).toEqual(['active', 'pending', 'pending', 'pending'])
    expect(states('parsing')).toEqual(['done', 'active', 'pending', 'pending'])
    expect(states('embedding')).toEqual(['done', 'done', 'active', 'pending'])
  })

  it('marks everything done when ready', () => {
    expect(states('ready')).toEqual(['done', 'done', 'done', 'done'])
  })

  it('gives no rows when failed, since the failing stage is unknown', () => {
    expect(ingestStages('failed')).toEqual([])
  })
})
