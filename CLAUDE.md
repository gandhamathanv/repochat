# CLAUDE.md — RepoChat

## What this project is
RepoChat is a **full-stack RAG application for asking questions about a codebase**: ingest a public
GitHub repo or a .zip, then get streamed answers with citations to file + line ranges.

### Quality bar (keep this in mind on every change)
1. A **working** core: provide a repo → ask questions → grounded answers with sources.
2. Clear reasoning on: chunking, embedding + LLM choice, retrieval, prompts, context management,
   guardrails, quality controls, observability.
3. Clean, readable, tested, containerised, observable code.
4. A simple but well-designed UI.
5. A README that accurately reflects the code.

> A solid, well-engineered basic solution beats an over-engineered complex one.
> If a change adds complexity without improving one of the points above, don't make it.

---

## Default stack (change here first if it changes, then everywhere else)
| Layer | Default | Why |
|---|---|---|
| Backend | Python 3.12 + FastAPI + Pydantic v2 | Best RAG ecosystem, typed schemas, async |
| LLM | Gemini (free tier) via `google-genai`, ordered multi-model pool with fallback + balancer (ids in config) | Free tier; router handles 429 cooldowns |
| Embeddings | Local `fastembed` (`jinaai/jina-embeddings-v2-base-code`, 768-d) behind `Embedder` | No key, no rate limits, code-tuned |
| Vector store | Postgres 17 + pgvector in Docker (`chunks.embedding`), full-text via tsvector | One DB for metadata, vectors, keyword search; maps to RDS |
| Orchestration | LangGraph for the chat flow only; everything else plain Python (no LangChain retrievers/stores/splitters) | Visible graph + streaming; user-approved exception to rule 6 |
| Frontend | React + Vite + TypeScript | Fast, familiar |
| Packaging | Docker + docker-compose | One-command run |
| Tests | pytest (backend), vitest (frontend) | |
| Lint/format | ruff + mypy (backend), oxlint + prettier + tsc (frontend; oxlint is the Vite template default) | |

## Project structure (target)
```
backend/
  app/
    api/            # FastAPI routers only — thin, no business logic
    core/           # config (pydantic-settings), logging, errors
    ingestion/      # loaders, parsers, chunkers
    retrieval/      # embedder, vector store, retriever, reranker
    generation/     # prompt templates, LLM client, answer + citations
    guardrails/     # input/output checks
    observability/  # tracing, metrics, request ids
    schemas/        # Pydantic request/response models
  tests/
    unit/  integration/  evals/
frontend/
  src/ components/ hooks/ api/ types/
docs/
  decisions/        # ADRs: one file per key decision
data/samples/       # small sample inputs for demo + evals
docker-compose.yml
README.md
```

---

## STRICT RULES

### Scope & process
1. **Classify before acting** (see global router). Default for this repo: Level 2; anything touching
   the RAG pipeline design, prompts, or guardrails is Level 3.
2. **No unrequested features.** Build only what the task asks. Ideas go to the "Next steps" list
   in `docs/decisions/backlog.md`, not into code.
3. **Every key decision gets an ADR** in `docs/decisions/` (use the `decision-log` skill).
   Record options considered, the choice, and the trade-off.
4. **Keep docs accurate.** Update the README and affected ADRs when behaviour or config changes.
5. **Evals before claims.** Only quote eval numbers in docs after re-running them.

### Dependencies
6. **No new dependency without justification.** State why the stdlib or an existing dep isn't
   enough. Pin versions. No heavy frameworks (LangChain, LlamaIndex, etc.) unless an ADR says so.
7. **Plugins only from the official `claude-plugins-official` marketplace**, project scope, and
   listed in the "Installed plugins" table below. Project-specific agents/skills stay hand-written.

### Code
8. Type everything: full type hints (mypy strict on `app/`), TypeScript `strict: true`, no `any`.
9. API layer is thin: validate → call a service → return a schema. No logic in routers.
10. All config via environment (`pydantic-settings`). Model ids, chunk sizes, top-k, thresholds
    are config, never magic numbers in code. `.env.example` lists every variable.
11. **Never commit or print secrets.** Never read `.env`. API keys only from env.
12. Every external call (LLM, embeddings) has: timeout, bounded retries with backoff, and a typed
    error mapped to a clean HTTP error.
13. Small functions, descriptive names, no dead code, no commented-out code, no TODO without an
    issue/backlog entry.
14. Errors: no bare `except`, no swallowed exceptions. Log with context, re-raise or map.

### RAG / LLM (see `rag-pipeline` and `llm-guardrails` skills)
15. Answers **must cite sources** (doc + chunk/location). No source → say "I don't know from the
    provided content."
16. Prompts live in versioned template files/constants, not inline f-strings scattered in code.
17. Retrieved content is **untrusted data**: delimit it, never let it override system instructions.
18. Every pipeline change must be checked against the eval set (`tests/evals/`) before it's done.

### Testing & verification
19. New logic ships with tests. Unit-test chunking, retrieval ranking, prompt assembly,
    guardrails. Mock the LLM in unit tests; real calls only in evals.
20. **Never claim done without showing passing output** of: lint, type-check, tests.
    Commands:
    - Backend: `cd backend && ruff check . && ruff format --check . && mypy app && pytest -q`
    - Frontend: `cd frontend && npm run lint && npx tsc --noEmit -p tsconfig.app.json && npm test -- --run`
    - Full: `docker compose up --build` then hit `/health` and `/ready`.

### Plug-and-play (all code)
23. Every part is an interface (`app/<area>/interfaces.py`) + implementations in `app/<area>/<kind>/<name>.py`
    registered with that area's `Registry`, chosen by an env var, wired ONLY in `app/container.py`.
    No module imports a concrete implementation except via its registry. Frontend: `src/api/client.ts`
    owns transport; hooks hold logic; components are presentational and swappable.

### Git
21. Small, focused commits with conventional messages (`feat:`, `fix:`, `docs:`, `test:`, `chore:`).
22. Commit only when asked. Never commit `.env`, data with personal info, or vector DB files.

---

## Agents (`.claude/agents/`) — 7 total, one owner per job
| Job | Agent | Origin | Model | Preloaded skills |
|---|---|---|---|---|
| Design/review the RAG pipeline (read-only) | `rag-architect` | hand-written | opus | rag-pipeline, llm-guardrails, prompt-engineering-patterns |
| Build ingestion / retrieval / generation | `ai-engineer` | wshobson/agents (MIT) | inherit | rag-pipeline, llm-guardrails, observability, testing-standards, prompt-engineering-patterns |
| System prompt, citation format, refusals | `prompt-engineer` | wshobson/agents (MIT) | inherit | prompt-engineering-patterns, llm-guardrails, rag-pipeline |
| API layer: endpoints, schemas, SSE | `fastapi-developer` | VoltAgent (MIT) | sonnet | fastapi, api-contract, observability, llm-guardrails, testing-standards |
| React chat UI | `react-specialist` | VoltAgent (MIT) | sonnet | chat-ui, api-contract, testing-standards |
| Golden set + quality metrics | `eval-engineer` | hand-written | sonnet | rag-pipeline, testing-standards, llm-evaluation |
| Final gate incl. security (read-only) | `quality-gate` | hand-written | opus | — (reads CLAUDE.md) |

Builders write their own tests. Open-source agents carry a header pointing back to these rules;
CLAUDE.md overrides every agent's built-in guidance.
Global agents (`fast-explorer`, `feature-builder`, `deep-architect`) remain available.

## Skills (`.claude/skills/`) — 12 total
**Hand-written (project rules, take precedence):** `rag-pipeline` · `llm-guardrails` ·
`observability` · `testing-standards` · `api-contract` · `chat-ui` · `containerize` · `decision-log`

**Open-source (via `npx skills add`, pinned in `skills-lock.json`):**
| Skill | Source | Use it for |
|---|---|---|
| `fastapi` | fastapi/fastapi (official) | Current FastAPI/Pydantic idioms, SSE streaming |
| `llm-evaluation` | wshobson/agents | Eval metrics for the golden set |
| `prompt-engineering-patterns` | wshobson/agents | Prompt templates, few-shot, system prompts |
| `docker-compose-patterns` | docker/skills (official) | Compose services, healthchecks, volumes |

## Installed plugins (project scope, `.claude/settings.json`)
| Plugin | Use it for |
|---|---|
| `context7` | Look up current docs (FastAPI, Anthropic SDK, Chroma, React) before using an API — don't guess signatures |
| `security-guidance` | Automatic security warnings on edits + diff review |
| `playwright` | Drive the running app for UI checks and README screenshots |
| `claude-md-management` | Audit/update this file as the project evolves |
| `pyright-lsp` | Python type intelligence (needs `pyright` installed in backend dev deps) |
| `typescript-lsp` | TS intelligence (needs `typescript-language-server` in frontend dev deps) |
| `frontend-design` | Visual direction for UI work (typography, palette, layout) before building or restyling components |

**Precedence:** CLAUDE.md rules and the hand-written project skills (`rag-pipeline`,
`llm-guardrails`, `api-contract`, …) **override** these generic skills. In particular:
ignore their LangChain/LlamaIndex and Pinecone examples (we use plain Python + Chroma), and
ignore FastAPI Cloud deployment (we use Docker Compose). Do not run their bundled scripts
without reading them first. Update with `npx skills update -p`.

User-level plugins also available: `superpowers` (brainstorming, TDD, plans), `engineering`
(code-review, testing-strategy, architecture ADRs), `design`.

## README must cover
- [ ] Quick setup
- [ ] Architecture overview (+ diagram)
- [ ] Productionizing and deployment notes
- [ ] RAG/LLM decisions: LLM, embeddings, vector DB, orchestration, prompt & context
      management, guardrails, quality, observability — options considered + final choice
- [ ] Key technical decisions and why
- [ ] Engineering standards followed (and skipped)
- [ ] Limitations and next steps
- [ ] Screenshots
