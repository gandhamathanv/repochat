import type {
  ChatRequest,
  ChatRequestMessage,
  ChatStreamEvent,
  FileContent,
  LlmStatus,
  Mention,
  ModelState,
  Repo,
  RepoFile,
  UsageReport,
} from '@/types/api'
import { readChatEvents } from './chatEvents'
import { ApiError, readApiError } from './errors'

/** The only module that knows URLs and transport. Swap it to change the backend. */
const BASE = '/api'

/** Custom header the backend requires on upload POSTs (CSRF: cross-site forms cannot set it). */
export const UPLOAD_CSRF_HEADER = 'X-Requested-With'
export const UPLOAD_CSRF_VALUE = 'codedocs'

async function request(path: string, init?: RequestInit): Promise<Response> {
  let response: Response
  try {
    response = await fetch(`${BASE}${path}`, init)
  } catch (caught) {
    if (init?.signal?.aborted) throw caught
    throw new ApiError('network_error', 'Could not reach the server. Please try again.')
  }
  if (!response.ok) throw await readApiError(response)
  return response
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await request(path, init)
  return (await response.json()) as T
}

export function listRepos(): Promise<Repo[]> {
  return requestJson<Repo[]>('/repos')
}

export function getRepo(id: string): Promise<Repo> {
  return requestJson<Repo>(`/repos/${encodeURIComponent(id)}`)
}

export async function listRepoFiles(repoId: string): Promise<RepoFile[]> {
  const body = await requestJson<{ files: RepoFile[] }>(
    `/repos/${encodeURIComponent(repoId)}/files`,
  )
  return body.files
}

export function getFileContent(repoId: string, path: string): Promise<FileContent> {
  const query = new URLSearchParams({ path })
  return requestJson<FileContent>(`/repos/${encodeURIComponent(repoId)}/files/content?${query}`)
}

export function createRepoFromUrl(url: string): Promise<Repo> {
  return requestJson<Repo>('/repos', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url }),
  })
}

export function uploadRepoZip(file: File, name?: string): Promise<Repo> {
  const form = new FormData()
  form.append('file', file)
  if (name) form.append('name', name)
  return requestJson<Repo>('/repos/upload', {
    method: 'POST',
    headers: { [UPLOAD_CSRF_HEADER]: UPLOAD_CSRF_VALUE },
    body: form,
  })
}

export async function deleteRepo(id: string): Promise<void> {
  await request(`/repos/${encodeURIComponent(id)}`, { method: 'DELETE' })
}

export function getUsage(repoId: string, since?: string): Promise<UsageReport> {
  const params = new URLSearchParams({ repo_id: repoId })
  if (since) params.set('since', since)
  return requestJson<UsageReport>(`/usage?${params.toString()}`)
}

export function getLlmStatus(): Promise<LlmStatus> {
  return requestJson<{ pools: Record<string, ModelState[]> }>('/llm/status')
}

/** POSTs the history and yields typed events from the SSE response. */
export async function* streamChat(
  repoId: string,
  messages: ChatRequestMessage[],
  signal: AbortSignal,
  mentions: Mention[] = [],
): AsyncGenerator<ChatStreamEvent> {
  const body: ChatRequest = { repo_id: repoId, messages }
  if (mentions.length > 0) body.mentions = mentions
  const response = await request('/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify(body),
    signal,
  })
  if (!response.body) throw new ApiError('empty_response', 'The server returned an empty response.')
  yield* readChatEvents(response.body)
}
