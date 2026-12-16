---
name: observability
description: Logging, tracing and metrics conventions for this repo — request ids, structured JSON logs, per-stage RAG timings, token/cost tracking, health endpoints. Use when adding endpoints, pipeline stages, or external calls.
---

# Observability

## Minimum bar (must exist)
- **Request id** middleware: accept `X-Request-ID` or generate one; put it in a contextvar,
  every log line, and the response header.
- **Structured JSON logs** (stdlib `logging` with a JSON formatter, or `structlog` if an ADR allows).
  Levels: INFO for request summary, DEBUG for stage details, WARNING for refusals/degradation,
  ERROR with stack for failures.
- **Per-query trace record** (one log event at the end of each chat request):
  `request_id, prompt_version, model, embed_model, top_k, retrieved_ids, top_score,
   refused, input_tokens, output_tokens, latency_ms_{embed,retrieve,generate,total}`.
- `GET /health` (liveness) and `GET /ready` (vector store + config loaded).

## Nice to have (only if time)
- `/metrics` Prometheus endpoint (request count, latency histogram, token counters).
- OpenTelemetry spans per stage, exporter configured by env (off by default).
- User feedback 👍/👎 on answers stored with request_id — great for README "quality" section.

## Never log
API keys, full document contents, full prompts in INFO, user PII. Truncate text fields to ~200 chars.

## Helper
Use a small `timed(stage)` context manager in `app/observability/` to record stage latencies
instead of scattering `time.perf_counter()` calls.
