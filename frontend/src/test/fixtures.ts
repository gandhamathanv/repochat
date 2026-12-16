import type { Repo, Source, UsageSummary } from '@/types/api'

export const source1: Source = {
  n: 1,
  path: 'app/api/users.py',
  start_line: 10,
  end_line: 40,
  symbol: 'list_users',
  language: 'python',
  kind: 'code',
  snippet: 'def list_users():\n    return []',
  url: 'https://github.com/o/r/blob/abc/app/api/users.py#L10-L40',
}

export const usage: UsageSummary = {
  request_id: 'r1',
  steps: [
    {
      step: 'rewrite',
      model: 'gemini-3.6-flash',
      input_tokens: 100,
      output_tokens: 20,
      estimated: false,
      latency_ms: 300,
      attempts: [{ model: 'gemini-3.6-flash', outcome: 'ok' }],
    },
    {
      step: 'answer',
      model: 'gemini-3.8-flash',
      input_tokens: 1742,
      output_tokens: 292,
      estimated: false,
      latency_ms: 1900,
      attempts: [
        { model: 'gemini-3.6-flash', outcome: 'rate_limited' },
        { model: 'gemini-3.8-flash', outcome: 'ok' },
      ],
    },
  ],
  total: { input: 1842, output: 312, total: 2154 },
}

export function makeRepo(overrides: Partial<Repo> = {}): Repo {
  return {
    id: 'repo-1',
    name: 'owner/repo',
    source: 'github',
    url: 'https://github.com/owner/repo',
    commit_sha: 'abcdef1234',
    status: 'ready',
    progress: 1,
    file_count: 3,
    chunk_count: 9,
    error: null,
    created_at: '2026-12-11T00:00:00Z',
    updated_at: '2026-12-11T00:00:00Z',
    ...overrides,
  }
}
