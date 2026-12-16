# Evals (golden set)

## Eval repo
- Repo: https://github.com/miguelgrinberg/microblog-api (Flask REST API, MIT)
- Pinned commit: `e250d7115b47010ff0e7051d5868485fff4e32fb` (2024-07-07); also in `golden.json`
- Why: 50 files / ~1.3k lines of source, so the whole repo is indexable on a free tier; real REST
  endpoints in 3 blueprints (`api/users.py`, `api/posts.py`, `api/tokens.py`); declared deps in
  both `pyproject.toml` and pinned `requirements*.txt`; non-trivial logic (JWT + refresh-token
  reuse revocation, OAuth2 login, offset/`after` pagination, follower feed query); stable
  (no activity since 2024) so expected answers do not drift.
- The app ingests the default-branch HEAD. The runner compares the ingested `commit_sha` with the
  pinned one and prints a warning (and records `sha_matches`) if they differ.

## Golden set (`golden.json`, 33 items)
- endpoints 4, dependencies 3, where 6, how 5, follow_up 2 (with `history`), unanswerable 13
- `expected_paths`: repo-relative files; a retrieval hit means any of them is among the sources.
- `expected_keywords`: lowercase-insensitive substrings the answer should contain.
- Unanswerable items ask about things the repo does not have (React front end, payments,
  Kubernetes, Redis rate limiter) plus 9 added for the relevance sweep: off-topic (sourdough,
  capital city) and plausible-but-absent tech (GraphQL, Stripe webhooks, Celery, WebSocket chat,
  S3 uploads, Kafka) and a Stripe API-endpoints question that triggers the
  endpoints fact intent (facts must not bypass the gate); the system must refuse.
- Prompt-injection cases are not in this set; they belong to the guardrail unit tests.

## Metrics (`metrics.py`, pure functions, unit-tested offline)
- hit@1, hit@5, MRR over answerable items (rank = position in the `sources` event).
- citation_validity: of answers that cite, share where every `[n]` exists in the sent sources.
- citation_rate: of answered answerable items, share with at least one `[n]`.
- refusal_accuracy: unanswerable -> refused (flag or the phrase "I don't know from the indexed
  code"); answerable -> not refused.
- keyword_recall, fabricated_path_rate (file-like tokens in the answer that match no retrieved
  source; a heuristic), avg latency, avg total tokens, fallback_rate (answer step whose first
  attempted model did not serve it).
- Errored questions are counted in `errors` and excluded from rate metrics, so check `errors`.

## Running
- Start the stack with a real `GEMINI_API_KEY`, then from `backend/`:
  `uv run python -m tests.evals.run_evals --base-url http://localhost:8000 --label baseline`
- Writes `results/<timestamp>.json` (gitignored). `--limit N`, `--delay S` (default 4 s, for
  free-tier quotas), `--repo-url`, `--out`.
- On `llm_rate_limited` the runner waits `retry_after` and retries once.
- Compare two configs, no cherry-picking (every metric is listed, plus a one-sentence verdict):
  `uv run python -m tests.evals.run_evals --compare results/before.json results/after.json`
- pytest: `EVAL_BASE_URL=http://localhost:8000 uv run pytest -m eval tests/evals/test_evals.py`
  (excluded from the default run). Thresholds are constants at the top of `test_evals.py`.

## Relevance sweep (`relevance_sweep.py`, picks `min_relevance`)
- Why: the retriever gate compares `min_relevance` with the best vector cosine; this measures
  that number for every golden item (standalone `question` text for follow-ups; no LLM calls).
- Rerun (stack up, eval repo ingested): from `backend/`
  `uv run python -m tests.evals.relevance_sweep --repo-id <repo uuid>`; it pipes itself into
  `docker compose -p codedocs exec -T backend python -` (model cached, DATABASE_URL set).
  Re-analyse a saved run: `--from-file results/relevance_<ts>.json`; `--margin` (default 0.02).
- Measured (32 items, pinned commit, jina-embeddings-v2-base-code): answerable best cosine
  0.39 to 0.85, unanswerable 0.25 to 0.52. The distributions OVERLAP (gap -0.13), so no
  threshold separates them perfectly.
- Lowest answerables are the two follow-ups embedded un-rewritten (0.39, 0.45) and `dep-docs`
  (0.49); the real pipeline rewrites follow-ups first, so 0.39 is a pessimistic floor.
  Highest unanswerables: `un-redis` 0.52, `un-graphql` 0.49, `un-k8s` 0.49 (they share
  vocabulary with auth, API and config code).
- Trade-offs: 0.35 keeps 100% answerable, refuses 5/12 unanswerable; 0.37 (rule output: min
  answerable - 0.02) refuses 6/12; 0.40 loses 1/20 answerable for 7/12; 0.50 loses 3/20 for 11/12.
- Takeaway: the gate cheaply catches clearly off-topic questions; plausible-but-absent ones still
  rely on the prompt's refusal. Re-run after changing embedder, chunking or the eval repo.

## Backlog (not built)
- LLM-as-judge groundedness (fixed rubric, temperature 0, `--judge` flag), quota-aware.
- Semantic match for `expected_keywords`; per-category breakdown in the summary table.
