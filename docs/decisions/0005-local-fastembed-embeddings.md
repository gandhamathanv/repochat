# 0005: Local embeddings with fastembed (jina code model)
Date: 2026-12-11   Status: accepted
## Context
- Ingest embeds hundreds-thousands of chunks; free-tier LLM quotas should go to answers only.
## Options
- A: Voyage (code-tuned, + quality; − paid key, API calls on ingest)
- B: Gemini embeddings (+ same key; − shares free-tier quota)
- C: OpenAI embeddings (− another key)
- D: Local `fastembed` (ONNX, no torch) with `jinaai/jina-embeddings-v2-base-code`, 768-d (+ no API cost, code-specific, offline after download; − ~640 MB model, CPU memory, slower)
## Decision
- D. Behind the `Embedder` Protocol (`EMBEDDER`, `EMBEDDING_MODEL`, `EMBEDDING_DIM`); dimension is checked against the model at startup and by `/ready` against the DB column.
- Model cached in `model_cache` volume (`MODEL_CACHE_DIR`).
## Why / trade-off
- Incident (commit `f2a4499`): long chunks made attention memory blow up (quadratic in tokens) and OOM'd the container. Fix: `EMBEDDING_MAX_CHARS=2000` caps only the embedder input (stored chunk stays whole), `EMBEDDING_BATCH_SIZE=8`.
- After the fix: ingest of microblog-api (47 files, 235 chunks) peaked ~1.7 GB.
- Truncated input means the tail of a long chunk is not in its vector (it is still in FTS).
- First start is slow (download); changing model dim needs a new DB column/recreate.
## Evidence
- none yet (no embedding-model comparison run).
## Prod path
- move embedding to the worker; or hosted embeddings (Voyage/Vertex) by adding one `Embedder` file.
