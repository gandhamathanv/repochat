# 0015: Keyword AND-then-OR, stricter relevance gate, overlap dedupe
Date: 2026-12-11   Status: accepted
## Context
- FTS OR'ed every term, so almost any question shared one word with the code and got a keyword hit.
- Any keyword hit bypassed the relevance gate (0008), so off-topic questions always reached the LLM.
- Neighbouring / nested chunks of one file (class + its method, overlapping windows) could fill several of the top-k slots with the same lines.
## Options
- Gate: A: keep "any keyword hit passes" (− gate useless) · B: drop keyword from the gate, cosine only (− exact identifiers with low cosine get refused) · C: only an all-words keyword match passes (+ keeps identifier lookups, − natural-language questions with one extra word fall back to cosine)
- AND query: A: flat AND of all terms (− `getUserById` expands to `getuserbyid` + parts and the `simple` parser keeps `createApp` whole but splits `get_user_by_id`, so flat AND misses both) · B: per word, whole identifier OR all of its parts; AND across words
- Dedupe: A: none · B: drop a chunk when higher-ranked same-file chunks cover >= ratio of its own lines (measured against the shorter range, a small high-ranked tail window wiped out a large chunk) · C: content-similarity dedupe (− needs embeddings comparison, more cost)
## Decision
- FTS runs the all-words query first (label `keyword`); if it yields fewer than k hits and the OR query differs, the leg is topped up with OR hits (label `keyword_any`, no duplicates); all-words hits stay first. Labels are constants in `retrieval/interfaces.py`; not exposed by the API.
- Gate: refuse without LLM unless pinned mentions, or a repo fact matched the query text (score > 0; zero-score facts are still used as context but do not pass), or an all-words keyword hit, or best cosine >= `MIN_RELEVANCE`. OR-fallback hits alone do not pass.
- Dedupe (`retrieval/dedupe.py`): after fusion + facts-first, before rerank/top-k; pinned chunks are anchors. `DEDUPE_OVERLAP_RATIO`=0.5: a chunk is dropped when the union of kept same-file ranges covers >= that share of the chunk's own lines; 0 = off; 1.0 = only when fully covered. Repo facts are never dropped or used as anchors (file-tree parts all sit at `<repo>` 1-1; route facts share lines with code).
## Why / trade-off
- A higher-ranked big chunk (class 1-100) drops a more precise nested one (method 10-20), but a small high-ranked chunk never drops a larger one.
- All-words match is still lexical: a question naming two real identifiers from different files falls back to OR and relies on cosine.
- `MIN_RELEVANCE=0.35` from `tests/evals/relevance_sweep.py` (32 golden items): keeps 20/20 answerable, refuses 5/12 unanswerable on cosine alone. Distributions overlap (min answerable 0.39, max unanswerable 0.52), so "plausible but absent" questions (Redis, GraphQL, k8s, S3) still rely on the prompt refusal. 0.37 = stricter alternative (6/12), thinner margin.
## Evidence
- Eval `retrieval-gate-v2` (33 items, microblog-api @ pinned sha) vs `file-viewer-v1`: hit@1 0.60 / hit@5 0.85 / MRR 0.71 / citation validity 1.00 unchanged; refusal accuracy 0.96 -> 0.97; fabricated paths 0.04 -> 0.00; avg latency 2.16 s -> 1.16 s; avg tokens 3006 -> 2451; 0 errors.
- Gate refused 4/13 unanswerable without an LLM call (payments, capital, websocket, kafka); the LLM refused the other 9; 0 answerable refused by the gate.
- Remaining miss (pre-existing, also in file-viewer-v1): `where-pagination` retrieves only `tests/test_pagination.py`, so the model refuses.
- Relevance sweep `relevance_20261211T073014Z`: min answerable cosine 0.39, max unanswerable 0.56; 0.35 keeps 20/20 answerable.
## Prod path
- tune `MIN_RELEVANCE` / `DEDUPE_OVERLAP_RATIO` from evals; reranker would make dedupe order more trustworthy.
