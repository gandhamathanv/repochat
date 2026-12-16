# API contract (backend ⇄ frontend)

Source of truth for request/response shapes: `backend/app/schemas/{repo,chat}.py`.
Frontend mirror: `frontend/src/types/api.ts`. Change both together.

## Errors
Every non-2xx response: `{"error": {"code": "<snake_code>", "message": "<user-safe text>"}}`
(validation errors included — FastAPI's default `{"detail": [...]}` is replaced).

| HTTP | code | when |
|---|---|---|
| 403 | `forbidden` | `POST /api/repos/upload` without the `X-Requested-With` header (CSRF guard) |
| 404 | `not_found` | unknown repo id |
| 409 | `repo_not_ready` | chat on a repo whose status ≠ `ready` |
| 413 | `upload_too_large` | zip over `MAX_REPO_MB` |
| 422 | `invalid_input` | validation (bad URL, empty messages, too long, …); also a chat question rejected by an input guard (before streaming starts) |
| 429 | `llm_rate_limited` | chat only, and only when it happens before the first SSE event (e.g. during query rewrite or retrieval); sends a `Retry-After` header (seconds) |
| 500 | `internal_error` | anything unexpected |

## Health
- `GET /health` → `{"status":"ok"}` (process up)
- `GET /ready` → 200 `{"status":"ready","checks":{...}}` or 503 `{"status":"not_ready","checks":{...}}`;
  checks: `database`, `migrations`, `embedding_model`, `vector_dim` (config dim == DB column dim), `llm_key`.

## Repos
`Repo` = `{id, name, source: "github"|"zip", url, commit_sha, status, progress (0–1), file_count, chunk_count, error, created_at, updated_at}`
`status`: `queued → fetching → parsing → embedding → ready` or `failed` (with `error`).

| Method | Path | Body | Response |
|---|---|---|---|
| POST | `/api/repos` | `{"url":"https://github.com/owner/repo"}` | 202 `Repo` |
| POST | `/api/repos/upload` | multipart, field `file` (.zip), optional field `name`; header `X-Requested-With: codedocs` required (forces a CORS preflight); body over `MAX_REPO_MB` + 1 MB → 413 before parsing | 202 `Repo` |
| GET | `/api/repos` | — | 200 `Repo[]` (newest first) |
| GET | `/api/repos/{id}` | — | 200 `Repo` (UI polls this while not ready/failed) |
| GET | `/api/repos/{id}/files` | — | 200 `{"files":[{"path","language","chunk_count"}]}` (indexed files only, repo facts excluded, ordered by path; 404 unknown repo, 409 `repo_not_ready`). Feeds the `@` mention picker; folders are derived client-side from the paths |
| GET | `/api/repos/{id}/files/content?path=` | — | 200 `{"path","language","line_count","content","url"}`: the whole indexed file as stored at ingest (secrets masked); `url` is a commit-pinned GitHub link (null for zip repos). `path` is normalised like a mention path; `..`, absolute paths, NUL, empty or > 500 chars are 422 `invalid_input`; 404 `not_found` (unknown repo) or `file_not_found` (not stored, e.g. a repo indexed before this endpoint existed: re-index it); 409 `repo_not_ready` |
| DELETE | `/api/repos/{id}` | — | 204 |

Re-adding the same GitHub URL creates a new repo row (old one can be deleted). `DELETE` cancels a running ingest and removes the repo's files. At most `MAX_CONCURRENT_INGESTS` ingests run at once; the rest stay `queued`. Cloned/extracted sources are deleted after ingest (snippets come from stored chunks).

## Chat — `POST /api/chat`
Body: `{"repo_id": "<uuid>", "messages": [{"role": "user"|"assistant", "content": "..."}]}` (last role = user).
Optional `"mentions": [{"kind":"file"|"folder","path":"api/tokens.py"}]` — files/folders the user pinned with `@`. At most `MAX_MENTIONS` (default 5, else 422 `invalid_input`). Paths are normalised (`./`, duplicate or trailing `/` removed, `\` read as `/`, duplicates dropped); `..` segments, absolute paths, NUL, empty or > 500 chars are 422. Mentions are pinned as context: their chunks (best match to the question first, at most `MENTION_MAX_CHUNKS`, default `TOP_K // 2`, but every mention that matches an indexed file gets at least its best chunk) come first in `sources`, then the normal hybrid search fills the rest. They bypass the relevance gate. A path that matches no indexed file is ignored (and logged).
Response: `text/event-stream`. Each frame: `event: <type>\ndata: <json>\n\n`; `data` is the event object
**without** its `type` field.

| event | data | notes |
|---|---|---|
| `sources` | `{"sources":[{"n":1,"path":"app/api/users.py","start_line":10,"end_line":40,"symbol":"list_users","language":"python","kind":"code","snippet":"...","url":"https://github.com/o/r/blob/<sha>/app/api/users.py#L10-L40"}]}` | always first; `[]` on refusal |
| `token` | `{"text":"..."}` | answer deltas; may contain `[n]` citation markers |
| `usage` | `{"usage": UsageSummary}` | sent after the rewrite call, whenever usage updates, at least once before `done` |
| `done` | `{"usage": UsageSummary \| null, "timings_ms": {"rewrite":..,"retrieve":..,"generate":..,"total":..}, "refused": false}` | last frame on success |
| `error` | `{"code":"llm_rate_limited","message":"All models are busy, try again in 42 s","retry_after":42.0}` | last frame on failure after the stream started |

**Where a chat failure surfaces.** A failure before the first event (input-guard rejection, retrieval or other setup error) is a normal HTTP error from the error table above (`422 invalid_input`, `429` + `Retry-After`, ...), with a JSON body and no event stream. `sources` is the first event, so once it is sent the status is already 200 and every later failure — including the answer LLM being rate limited or failing mid-stream — ends the stream with one `error` event instead. The answer call therefore normally reaches the client as an `error` frame (with `retry_after`), not as HTTP 429.

`UsageSummary` = `{"request_id": str, "steps": [UsageStep], "total": {"input": int, "output": int, "total": int}}`
`UsageStep` = `{"step": "rewrite"|"answer", "model": str, "input_tokens": int, "output_tokens": int, "estimated": bool, "latency_ms": int|null, "attempts": [{"model": str, "outcome": "ok"|"rate_limited"|"cooling"|"over_budget"|"error"}]}`

**Refusal** (no relevant sources; LLM not called): `sources {"sources":[]}` → `token {"text":"I don't know from the indexed code. ..."}` → `done {"usage":{... "steps":[] ...}, "refused": true}`.

Citation rule: the answer cites `[n]` matching `sources[].n`. Tokens stream as they arrive, so the server's `citation_check` output guard runs on the finished answer and logs invalid markers (metrics); the client renders only markers whose `n` is in `sources` as citations and leaves any other `[n]` as plain text.

## Usage & models
- `GET /api/usage?repo_id=<uuid>&since=<iso8601>` → `{"requests": int, "input_tokens": int, "output_tokens": int, "total_tokens": int, "by_step": {"answer": int, ...}, "by_model": {"gemini-3.6-flash": int, ...}}`
- `GET /api/llm/status` → `{"pools": {"answer": [ModelState], "rewrite": [ModelState]}}`,
  `ModelState` = `{"provider", "model", "available": bool, "cooling_until": iso8601|null, "requests_this_minute", "tokens_this_minute", "requests_today", "rpm", "tpm", "rpd"}`
