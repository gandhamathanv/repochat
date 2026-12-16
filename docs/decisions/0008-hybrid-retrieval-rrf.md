# 0008: Hybrid retrieval (pgvector + Postgres FTS) fused with RRF
Date: 2026-12-11   Status: accepted
## Context
- Code questions mix semantic ("how is auth handled") and exact identifiers (`refresh_token`); dense-only misses exact names.
## Options
- A: Dense only (+ simple; − identifiers)
- B: Dense + FTS, fused with reciprocal rank fusion (+ no score normalisation; − rank-based score has no absolute meaning)
- C: B + reranker (+ quality; − another model/API; interface exists, default `none`)
## Decision
- B. `RETRIEVER=hybrid`: both legs `CANDIDATE_K`=30, `FUSION=rrf` with `RRF_K`=60, final `TOP_K`=8. FTS config is `simple` (no stemming) over symbol + path + content, symbol/path weighted higher.
- Intent (`retrieval/intent.py`): keyword rules -> endpoints | dependencies | structure | code; fact chunks first for the first three.
- Relevance gate: RRF scores are rank-based, so `MIN_RELEVANCE` is compared with the best cosine score of the vector leg; an FTS or fact match still passes. Below it, the pipeline refuses without calling the LLM. (Superseded by 0015: only an all-words FTS match passes.)
## Why / trade-off
- Keyword-rule intent is simple and explainable but brittle.
- `MIN_RELEVANCE=0.0` (gate effectively off) until tuned against the unanswerable eval items.
- `simple` FTS config: no stemming, exact tokens only.
## Evidence
- none yet: hit@5 / MRR in README eval section; no dense-only vs hybrid comparison run yet.
## Prod path
- reranker (`RERANKER`), tune k/threshold from evals, HNSW `ef_search`.
