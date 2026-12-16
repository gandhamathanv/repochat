# RepoChat

Chat with any codebase. Point RepoChat at a public GitHub repository (or upload a `.zip`), ask questions in plain English, and get streamed answers with `[n]` citations that link to exact files and line ranges.

It is a complete retrieval-augmented generation (RAG) application: code-aware chunking, local embeddings, hybrid retrieval in Postgres, a multi-model LLM router, guardrails, token accounting, and a React UI, all runnable with one `docker compose up`.

![Cited answer with code panel open on the cited lines](docs/screenshots/ux-codepanel.png)
![Endpoints answer with source cards and token usage](docs/screenshots/ux-answer.png)
![Off-topic question refused by the relevance gate, no LLM call](docs/screenshots/ux-refusal.png)

## Features

- **Ingest** a public GitHub URL (shallow clone) or a `.zip` upload; progress is shown per stage (fetch, parse, embed).
- **Code-aware chunking** with tree-sitter at function/class/method boundaries, plus "repo fact" chunks (dependency manifests, route definitions, file tree, README) so questions like "what endpoints exist?" work.
- **Hybrid retrieval**: pgvector cosine search and Postgres full-text search, fused with Reciprocal Rank Fusion.
- **Streamed answers over SSE** with inline citations; clicking a citation opens the cited lines in a source panel.
- **Relevance gate**: clearly off-topic questions are refused without calling the LLM.
- **`@file` / `@folder` mentions** to pin context, and a file browser/viewer for the ingested repo.
- **LLM router**: ordered pool of Gemini models with per-model cooldowns on 429, bounded retries, fallback and selectable balancers.
- **Live token usage** per answer and per session, persisted per LLM call.
- **Guardrails**: input length/injection checks, citation validation, secret masking before embedding, zip-slip and size limits on ingest.
- **Evaluation harness**: a golden question set with retrieval, citation and refusal metrics.

## Architecture

```mermaid
flowchart LR
  B[Browser<br/>React + Vite + TS] -->|/api| P[Vite dev proxy<br/>nginx in prod]
  P --> API[FastAPI]

  subgraph Ingest [Ingestion job - in-process background task]
    direction LR
    F[fetch<br/>GitHub shallow clone / zip] --> FL[file filter<br/>gitignore + limits] --> CH[tree-sitter chunker<br/>line-window fallback] --> RF[repo facts<br/>manifests, routes, tree, README] --> M[secret mask] --> E[fastembed<br/>jina code, 768-d] --> PG[(Postgres + pgvector<br/>chunks, repos, llm_usage)]
  end

  subgraph Chat [Chat - LangGraph]
    direction LR
    G[guard_input] --> RW[rewrite<br/>turn 2+ only] --> IN[route_intent] --> RT[hybrid retrieve<br/>pgvector + FTS, RRF]
    RT --> GEN[generate<br/>model router] --> FIN[finalize]
    RT -.no relevant sources.-> REF[refuse] --> FIN
  end

  API -->|POST /api/repos, /upload| Ingest
  API -->|POST /api/chat| Chat
  RT <--> PG
  GEN --> R{{Model router<br/>Gemini pool: priority / round_robin / least_used<br/>429 -> cooldown -> next model}}
  R --> GM[(Gemini API)]
  FIN -->|SSE: sources, token, usage, done / error| B
```

The chat graph exported from LangGraph is in [`docs/diagrams/chat-graph.mmd`](docs/diagrams/chat-graph.mmd).

- Chat is stateless: the frontend sends the full message list each turn.
- SSE events: `sources` -> `token`* -> `usage` (1+) -> `done` | `error` ([ADR 0001](docs/decisions/0001-chat-streaming-contract.md)).
- Other endpoints: `GET /health` (process up), `GET /ready` (DB, migrations, embedding model, vector dimension, LLM key), `GET /api/usage` (token totals), `GET /api/llm/status` (per-model availability). Full contract in [`docs/api-contract.md`](docs/api-contract.md).

### Where vectors live

- Postgres 17 with pgvector (`pgvector/pgvector:pg17`). Table `chunks` holds `embedding vector(768)`, `repo_id`, `path`, `language`, `kind` (code | text | repo_fact), `symbol`, `start_line`, `end_line`, `content`, `commit_sha` and a generated `tsv tsvector`.
- Indexes: HNSW on `embedding` (cosine), GIN on `tsv`, btree on `repo_id`; `chunks.repo_id` cascades on repo delete.
- Other tables: `repos`, `llm_usage`, `schema_migrations`. Migrations are plain SQL in `backend/migrations/`, applied at startup.
- Docker volumes: `pgdata` (database), `repos_data` (cloned/extracted sources), `model_cache` (embedding model).

### Plug-and-play parts

Each part is a `Protocol` in `app/<area>/interfaces.py`, one file per implementation registered with `@<registry>.register("name")`, and selected by an environment variable. `app/container.py` is the only place that maps names to implementations, and tests inject fakes through `Container.with_overrides(...)`.

| Part | Env var | Default | Alternatives |
|---|---|---|---|
| Chunker | `CHUNKER` | `treesitter` | `line_window` |
| Secret masker | `SECRET_MASKER` | `regex` | `none` |
| Query rewriter | `QUERY_REWRITER` | `llm` | `none` |
| LLM balancer | `LLM_BALANCER` | `priority` | `round_robin`, `least_used` |
| Usage store | `USAGE_STORE` | `postgres` | `memory` |
| Input / output guards | `INPUT_GUARDS` / `OUTPUT_GUARDS` | `length,injection_hint` / `citation_check` | any subset |
| Fact extractors | `FACT_EXTRACTORS` | `manifests,routes,file_tree,readme` | any subset |
| Embedder, vector store, keyword index, fusion, reranker, retriever, job runner, repo registry, prompt set, chat pipeline | see `.env.example` | one implementation each | extension points |

To add an implementation: create `app/<area>/<package>/<name>.py` with a factory decorated `@<registry>.register("<name>")`, then set the env var to `<name>`. The registry imports the module on first use.

## Design decisions and trade-offs

Each decision has a short ADR in [`docs/decisions/`](docs/decisions/); unfinished ideas are in [`backlog.md`](docs/decisions/backlog.md).

**LLM: Gemini model pool** ([ADR 0003](docs/decisions/0003-llm-gemini-model-pool.md)). Free-tier limits are per model and per project, so 429s are expected. An ordered pool (`LLM_MODELS`, with lighter `REWRITE_MODELS` for query rewriting) sits behind one client. A 429 cools the model down for `LLM_COOLDOWN_SECONDS` (or the provider's retry delay if longer; daily quota until the next reset), transient errors are retried once, and fallback to the next model only happens before the first streamed event. Model ids live in config only. Trade-off: free-tier privacy (see Limitations) and per-process model state.

**Embeddings: local `jinaai/jina-embeddings-v2-base-code`** via fastembed/ONNX, 768-d ([ADR 0005](docs/decisions/0005-local-fastembed-embeddings.md)). No API quota or cost during ingest and a code-specific model, at the price of a ~640 MB download and a memory-heavy embed step (batch size 8, input capped at `EMBEDDING_MAX_CHARS`; stored chunks stay whole).

**Vector store: Postgres + pgvector** ([ADR 0006](docs/decisions/0006-postgres-pgvector-storage.md)). One database for metadata, vectors, keyword search and usage rows; fewer moving parts and maps directly to managed Postgres.

**Orchestration: LangGraph for control flow only** ([ADR 0004](docs/decisions/0004-langgraph-orchestration-only.md)). The chat flow has branches (guard may stop, follow-ups rewrite, retrieval may refuse without an LLM call), so an explicit graph beats implicit branching. Nodes call plain Python; no LangChain retrievers, vector stores or splitters, so chunking and retrieval stay visible.

**Chunking** ([ADR 0007](docs/decisions/0007-tree-sitter-chunking-and-repo-facts.md)). Tree-sitter chunks at function/class/method boundaries with a header (path, class, imports) so citations point at a function rather than an arbitrary window; other files use line windows (`CHUNK_MAX_LINES`=120, overlap 10). Repo-fact chunks answer structural questions. Limits: 50 MB, 2000 files, 500 KB per file; `.gitignore` is respected.

**Retrieval** ([ADR 0008](docs/decisions/0008-hybrid-retrieval-rrf.md), [0015](docs/decisions/0015-retrieval-gate-and-dedupe.md)). Vector and full-text search each return `CANDIDATE_K`=30, merged with RRF (`RRF_K`=60), final `TOP_K`=8. A keyword-rule intent step puts repo-fact chunks first for endpoint/dependency/structure questions (simple and explainable, but brittle). A relevance gate refuses without calling the LLM unless there is a pinned mention, a matching repo fact, an all-words keyword hit, or best cosine >= `MIN_RELEVANCE`=0.35 (chosen with `tests/evals/relevance_sweep.py`; it kept 20/20 answerable questions). Overlapping chunks from the same file are deduplicated.

**Prompts and context**. Prompts are versioned files (`backend/app/generation/prompts/v1.py`). Sources are wrapped in `<source n path lines>` tags and the system prompt treats them as untrusted data. A token budget (`CONTEXT_TOKEN_BUDGET`=12000, estimated as chars/4) covers system prompt, history and sources; oldest turns drop first and sources are renumbered after trimming. From turn 2 one cheap LLM call rewrites the question into a standalone query.

**Guardrails** ([ADR 0009](docs/decisions/0009-citations-and-guardrails.md)). Message count/length caps; injection phrasing is flagged and logged, not blocked (the defence is structural, not guaranteed). Citations are checked after the stream and the client only renders `[n]` markers that exist in `sources`. Ingest accepts GitHub https URLs only, uses a shallow clone with hooks and symlinks off, checks zip-slip/symlink/size, and masks secrets before anything is embedded or sent to the LLM.

**Observability** ([ADR 0011](docs/decisions/0011-token-usage-tracking.md)). JSON logs with request id, per-stage timings (`rewrite`, `retrieve`, `generate`, `total`) in the `done` event, and every LLM call recorded in `llm_usage` (tokens, estimated flag, latency, attempts). Usage streams live to the UI. Optional LangSmith tracing is off by default.

**Streaming** ([ADR 0001](docs/decisions/0001-chat-streaming-contract.md)). SSE over POST so the LLM stays inside FastAPI and the browser still gets tokens as they arrive.

## Tech stack

- **Backend:** Python 3.12, FastAPI, Pydantic v2 / pydantic-settings, psycopg (pooled), LangGraph, `google-genai`, fastembed, tree-sitter
- **Data:** Postgres 17 + pgvector (HNSW, GIN full-text)
- **Frontend:** React, Vite, TypeScript, Tailwind, shadcn-style components, Vitest
- **Tooling:** uv, ruff, mypy (strict), pytest, oxlint, prettier, Docker Compose, nginx

## Quick start

Prerequisite: Docker with Compose v2. No local Python or Node needed.

```bash
cp backend/.env.example backend/.env      # then set GEMINI_API_KEY in backend/.env
docker compose up --build
```

- Frontend: http://localhost:5173, API: http://localhost:8000
- First start downloads the embedding model (~640 MB) into the `model_cache` volume; `/ready` returns 503 until it is loaded.
- Try it: add `https://github.com/miguelgrinberg/microblog-api`, wait for status `ready`, then ask "What API endpoints does it expose?".
- Dev stack: `db` + `backend` (uvicorn, hot reload) + `frontend` (Vite HMR, `/api` proxied).
- Production-style images (nginx serves the SPA and proxies `/api`, one published port, model baked into the image) are described in [`docs/deployment-notes.md`](docs/deployment-notes.md).

Get a Gemini API key from Google AI Studio; the free tier is enough to run the app.

## Configuration

Everything is configured through environment variables (pydantic-settings). Copy `backend/.env.example` to `backend/.env`; never commit `.env`. Frontend variables are in `frontend/.env.example`.

| Group | Variables (defaults from `.env.example`) |
|---|---|
| Secret | `GEMINI_API_KEY` (required for real answers) |
| Service | `LOG_LEVEL`=INFO, `CORS_ORIGINS`, `DATABASE_URL`, `DB_POOL_MIN`=1, `DB_POOL_MAX`=10, `DB_CONNECT_TIMEOUT_SECONDS`=30 |
| LLM pool | `LLM_MODELS`, `REWRITE_MODELS` (JSON lists), `LLM_BALANCER`=priority, `MODEL_STATE_STORE`=memory, `LLM_COOLDOWN_SECONDS`=60, `LLM_TIMEOUT_SECONDS`=60, `LLM_TRANSIENT_RETRIES`=1, `LLM_BACKOFF_BASE_SECONDS`=0.5, `LLM_MAX_OUTPUT_TOKENS`=2048, `CONTEXT_WINDOW_TOKENS`=1048576 |
| Ingestion | `INGEST_SERVICE`, `JOB_RUNNER`, `FILE_FILTER`, `CHUNKER`=treesitter, `FACT_EXTRACTORS`, `SECRET_MASKER`=regex, `REPO_REGISTRY`, `REPOS_DIR`, `MAX_REPO_MB`=50, `MAX_FILES`=2000, `MAX_FILE_KB`=500, `MAX_CONCURRENT_INGESTS`=1, `CLONE_TIMEOUT_SECONDS`=120, `CHUNK_MAX_LINES`=120, `CHUNK_OVERLAP_LINES`=10 |
| Embeddings and retrieval | `EMBEDDER`, `EMBEDDING_MODEL`, `EMBEDDING_DIM`=768, `EMBEDDING_BATCH_SIZE`=8, `EMBEDDING_MAX_CHARS`=2000, `MODEL_CACHE_DIR`, `VECTOR_STORE`, `KEYWORD_INDEX`, `FUSION`=rrf, `RRF_K`=60, `RERANKER`=none, `RETRIEVER`=hybrid, `CANDIDATE_K`=30, `TOP_K`=8, `MIN_RELEVANCE`=0.35, `DEDUPE_OVERLAP_RATIO`=0.5, `REPO_FACTS_SOURCE`, `REPO_FILES`, `MAX_MENTIONS`=5, `MENTION_MAX_CHUNKS` |
| Generation and guardrails | `CHAT_PIPELINE`, `QUERY_REWRITER`=llm, `PROMPT_VERSION`=v1, `INPUT_GUARDS`, `OUTPUT_GUARDS`, `MAX_MESSAGES`=50, `MAX_MESSAGE_CHARS`=4000, `HISTORY_TURNS`=6, `CONTEXT_TOKEN_BUDGET`=12000, `MAX_SNIPPET_CHARS`=4000 |
| Usage | `USAGE_STORE`=postgres |
| Tracing (optional) | `LANGSMITH_TRACING`, `LANGSMITH_API_KEY` (off by default; sends prompts including code snippets to LangSmith) |
| Frontend | `VITE_API_PROXY_TARGET`, `VITE_CONTEXT_WINDOW` |

## Tests

```bash
# Backend
cd backend && uv sync && uv run ruff check . && uv run ruff format --check . && uv run mypy app && uv run pytest -q

# Frontend
cd frontend && npm ci && npm run lint && npx tsc --noEmit -p tsconfig.app.json && npm test -- --run && npm run build
```

- Tests that need Postgres are marked `db` and skipped unless `TEST_DATABASE_URL` is set (the compose backend container sets it).
- The root frontend `tsconfig.json` has `"files": []`, so use `-p tsconfig.app.json` for a real type check.
- Evals call the real LLM and need the stack running: `cd backend && uv run python -m tests.evals.run_evals --base-url http://localhost:8000 --label baseline`. See [`backend/tests/evals/README.md`](backend/tests/evals/README.md).

### Evaluation

Golden set `backend/tests/evals/golden.json`: 33 questions (endpoints, dependencies, where/how, follow-ups, 13 unanswerable) on `miguelgrinberg/microblog-api` @ `e250d71`. Default config, Gemini free tier.

| Metric | baseline-v1 (24 questions) | retrieval-gate-v2 (33 questions) |
|---|---|---|
| hit@1 / hit@5 (expected file in sources) | 0.60 / 0.85 | 0.60 / 0.85 |
| MRR | 0.70 | 0.71 |
| citation rate / validity | 1.00 / 1.00 | 1.00 / 1.00 |
| refusal accuracy | 0.96 | 0.97 (13/13 unanswerable refused, 4 by the gate with no LLM call) |
| fabricated path rate | 0.00 | 0.00 |

Latency and keyword recall are not comparable between runs because the free-tier model mix differed (later runs were served by fallback models). Per-run results are in `backend/tests/evals/results/`.

## Project structure

```
backend/
  app/
    api/ core/ ingestion/ retrieval/ generation/ guardrails/ llm/ usage/ storage/ schemas/
    container.py        # composition root: the only place names map to implementations
  migrations/           # plain SQL, applied at startup
  tests/                # unit/ integration/ evals/
frontend/src/           # api/ hooks/ components/ lib/ types/
docs/                   # api-contract.md, deployment-notes.md, decisions/ (ADRs), diagrams/, screenshots/
docker-compose.yml      # dev stack
docker-compose.prod.yml # production-style override
```

## Limitations and roadmap

- No authentication, multi-user support or per-user rate limiting; public GitHub repos and zips only.
- One repo per chat; chat history is not stored server-side.
- Ingest jobs run in-process and are lost on restart; on startup, repos stuck mid-ingest are marked `failed` and must be re-added.
- Model cooldown state is per process; multiple replicas would need a shared store.
- The relevance gate (0.35) only catches clearly off-topic questions (4 of 13 unanswerable items in the eval); plausible-but-absent topics rely on the prompt's refusal behaviour.
- Retrieval misses some cross-file questions (for example router prefixes defined in another file).
- Citation markers are validated after the stream; invalid ones are logged server-side and hidden by the client.
- Embedding is memory-heavy (peak about 1.7 GB while ingesting a ~50-file repo).
- No CI pipeline and no browser end-to-end tests in CI.
- **Privacy:** on Gemini's unpaid tier Google may use prompts and responses to improve its products. Code snippets from ingested repos (after secret masking) are sent to Gemini, so do not ingest private code on the free tier. Optional LangSmith tracing would also send snippets to a third party.

Roadmap (see [`backlog.md`](docs/decisions/backlog.md)): auth and private repos, persisted threads, multi-repo questions, LLM-written repo summary at ingest, a reranker, a separate ingest worker with a queue, a shared model-state store, more route/manifest extractors, and an LLM-judge groundedness metric.

## Productionizing

A possible AWS layout: ECS Fargate for the API with a separate ingest worker fed by SQS (via `JOB_RUNNER`), RDS Postgres with pgvector (same schema), S3 for uploaded zips, Secrets Manager for `GEMINI_API_KEY`, CloudWatch/OpenTelemetry for logs and traces, and the static frontend on S3 + CloudFront. Embedding is CPU-bound and memory-heavy today, so size tasks accordingly or move it to the worker.
