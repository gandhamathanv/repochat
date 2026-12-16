# 0011: Token usage tracked per request, shown live
Date: 2026-12-11   Status: accepted
## Context
- Free-tier quotas are limited; users should see cost/context use.
## Options
- A: Log only (− invisible in UI)
- B: Per-call rows in Postgres + `usage` SSE events + UI chip (+ queryable, live; − extra table and event type)
## Decision
- B. `llm_usage` table (migration 002): request_id, repo_id, step (`rewrite` | `answer`), model, input/output/total tokens, `estimated`, `latency_ms`, `attempts` (jsonb). `USAGE_STORE=postgres` (also `memory`).
- Source of numbers: provider usage metadata; if missing, estimate and set `estimated=true`.
- Wire: `usage` event after the rewrite call and whenever usage updates, final figure in `done`; refusals report zero LLM steps. `GET /api/usage?repo_id=&since=` for totals / by_step / by_model.
- UI: `UsageChip` per answer (live `~` estimate = chars/4 until exact numbers arrive), `SessionUsage` header meter vs `VITE_CONTEXT_WINDOW`.
## Why / trade-off
- Makes per-step cost and fallback behaviour visible.
- Context-window meter uses a config constant, not per-model values.
- Local embedding tokens are not billed and not stored in `llm_usage` (only LLM steps).
## Evidence
- eval metrics `avg total tokens`, `fallback_rate`; numbers pending.
## Prod path
- export to CloudWatch/OTel metrics, per-user budgets.
