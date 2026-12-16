# 0010: Plug-and-play parts via Protocols, registries and one composition root
Date: 2026-12-11   Status: accepted
## Context
- Every part (chunker, embedder, vector store, retriever, LLM provider, balancer, guards, ...) may need swapping; several agents build parts in parallel.
## Options
- A: Direct imports and `if/else` on config (− every swap edits several files)
- B: DI framework (− new dependency)
- C: Protocol per area + one-file-per-implementation + name registry + `container.py` (+ no deps, easy to explain; − convention-based, lazy imports hide errors until first build)
## Decision
- C. `app/core/registry.py` `Registry.build(name, container)` imports `app/<area>/<package>/<name>.py` on first use; implementation registers with `@registry.register("name")`. `app/container.py` is the only module mapping settings -> implementations (cached properties). Tests use `Container.with_overrides(...)` with fakes.
- Env var per part, all in `app/core/config.py` and `backend/.env.example`.
- Frontend: `src/api/client.ts` owns transport, hooks hold logic, components are presentational.
## Why / trade-off
- Clear file ownership for parallel agents.
- Only some parts have a second implementation (see README table); the rest are seams, not features.
- Import-lint test exists: `backend/tests/unit/api/test_import_lint.py` (nothing outside the container imports a concrete implementation).
## Evidence
- tests build the container with fakes via `with_overrides` (`tests/unit/api/conftest.py`)
## Prod path
- add implementations (Voyage embedder, Qdrant store, queue job runner, Postgres model-state store) without touching callers.
