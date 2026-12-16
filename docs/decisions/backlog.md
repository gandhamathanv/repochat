# Backlog / next steps (not in v1)
- Auth / multi-user, private repos (token handling)
- Persisted chat history (server-side threads)
- Questions across several repos at once
- LLM-written repo/architecture summary at ingest
- Reranker (Voyage rerank / cross-encoder) — interface exists (`RERANKER`)
- Separate ingest worker container + queue (Postgres SKIP LOCKED / SQS) — interface exists (`JOB_RUNNER`)
- Shared model-state store for multiple backend replicas (`MODEL_STATE_STORE=postgres`/Redis)
- Stretch from plan if not reached: Go/Java chunking, Django/Spring routes, go.mod/pom/Cargo manifests, snippet side panel, LLM-judge groundedness metric
- Syntax highlighting (and virtualised lines for very large files) in the file viewer; needs a highlighter dependency or an ADR
