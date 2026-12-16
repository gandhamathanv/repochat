/** Mirror of docs/api-contract.md. Change both together. */

export type RepoSource = 'github' | 'zip'
export type RepoStatus = 'queued' | 'fetching' | 'parsing' | 'embedding' | 'ready' | 'failed'

export interface Repo {
  id: string
  name: string
  source: RepoSource
  url: string | null
  commit_sha: string | null
  status: RepoStatus
  progress: number
  file_count: number
  chunk_count: number
  error: string | null
  created_at: string
  updated_at: string
}

export interface Source {
  n: number
  path: string
  start_line: number
  end_line: number
  symbol: string | null
  language: string | null
  kind: string
  snippet: string
  url: string | null
}

export type AttemptOutcome = 'ok' | 'rate_limited' | 'cooling' | 'over_budget' | 'error'

export interface Attempt {
  model: string
  outcome: AttemptOutcome
}

export interface UsageStep {
  step: 'rewrite' | 'answer'
  model: string
  input_tokens: number
  output_tokens: number
  estimated: boolean
  latency_ms: number | null
  attempts: Attempt[]
}

export interface UsageTotal {
  input: number
  output: number
  total: number
}

export interface UsageSummary {
  request_id: string
  steps: UsageStep[]
  total: UsageTotal
}

export interface TimingsMs {
  rewrite?: number
  retrieve?: number
  generate?: number
  total?: number
}

export type ChatRole = 'user' | 'assistant'

export interface ChatRequestMessage {
  role: ChatRole
  content: string
}

export type MentionKind = 'file' | 'folder'

/** A file or folder pinned with "@"; `path` is repo-relative without a trailing slash. */
export interface Mention {
  kind: MentionKind
  path: string
}

export interface RepoFile {
  path: string
  language: string | null
  chunk_count: number
}

export interface ChatRequest {
  repo_id: string
  messages: ChatRequestMessage[]
  mentions?: Mention[]
}

export interface ErrorEventData {
  code: string
  message: string
  retry_after: number | null
}

export type ChatStreamEvent =
  | { event: 'sources'; data: { sources: Source[] } }
  | { event: 'token'; data: { text: string } }
  | { event: 'usage'; data: { usage: UsageSummary } }
  | { event: 'done'; data: { usage: UsageSummary | null; timings_ms: TimingsMs; refused: boolean } }
  | { event: 'error'; data: ErrorEventData }

export interface UsageReport {
  requests: number
  input_tokens: number
  output_tokens: number
  total_tokens: number
  by_step: Record<string, number>
  by_model: Record<string, number>
}

export interface ModelState {
  provider: string
  model: string
  available: boolean
  cooling_until: string | null
  requests_this_minute: number
  tokens_this_minute: number
  requests_today: number
  rpm: number | null
  tpm: number | null
  rpd: number | null
}

export interface LlmStatus {
  pools: Record<string, ModelState[]>
}

export interface ApiErrorBody {
  error: { code: string; message: string; request_id?: string }
}

export interface FileContent {
  path: string
  language: string | null
  line_count: number
  content: string
  url: string | null
}
