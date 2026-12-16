import type { RepoStatus } from '@/types/api'

export type StageState = 'done' | 'active' | 'pending'

export interface StageRow {
  id: 'fetch' | 'parse' | 'embed' | 'ready'
  label: string
  state: StageState
}

/**
 * The backend reports one `status` per repo (queued → fetching → parsing → embedding → ready,
 * or failed) plus a single 0..1 `progress`. Each status maps onto exactly one visible stage:
 *   queued    -> nothing started: every row pending
 *   fetching  -> Fetch active
 *   parsing   -> Fetch done, Parse active
 *   embedding -> Fetch + Parse done, Embed active
 *   ready     -> every row done
 *   failed    -> no rows: the data does not say which stage failed, so the caller shows the error
 * No per-stage progress exists, so only the active row can show the overall percentage.
 */
const STAGES: readonly Pick<StageRow, 'id' | 'label'>[] = [
  { id: 'fetch', label: 'Fetch' },
  { id: 'parse', label: 'Parse' },
  { id: 'embed', label: 'Embed' },
  { id: 'ready', label: 'Ready' },
]

const ACTIVE_INDEX: Record<RepoStatus, number> = {
  queued: -1,
  fetching: 0,
  parsing: 1,
  embedding: 2,
  ready: STAGES.length,
  failed: -1,
}

export function ingestStages(status: RepoStatus): StageRow[] {
  if (status === 'failed') return []
  const current = ACTIVE_INDEX[status]
  return STAGES.map((stage, index) => ({
    ...stage,
    state: index < current ? 'done' : index === current ? 'active' : 'pending',
  }))
}
