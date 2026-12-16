# 0006: Postgres + pgvector for everything
Date: 2026-12-11   Status: accepted
## Context
- Need vectors, keyword search, per-repo metadata, job status and usage rows. CLAUDE.md default was Chroma.
## Options
- A: Chroma (+ zero-ops; − separate store for metadata/FTS/jobs; pgvector is the stated prod path anyway)
- B: Qdrant (+ strong filtering; − another service)
- C: Postgres 17 + pgvector (+ one DB: vectors, `tsvector` FTS, repos, usage; transactional re-ingest; `ON DELETE CASCADE` per repo; − pgvector HNSW tuning is manual, Docker image needed)
## Decision
- C, image `pgvector/pgvector:pg17`, `chunks.embedding vector(768)`, HNSW cosine, GIN on generated `tsv`, volume `pgdata`.
- Plain SQL migrations (`backend/migrations/`, applied at startup, `schema_migrations` table); no ORM.
- Behind `VectorStore` / `KeywordIndex` interfaces.
## Why / trade-off
- Fewer moving parts; same technology as RDS.
- A Postgres container is required even for a demo.
- Embedding dim is baked into the column (`{{EMBEDDING_DIM}}` in migration 001).
## Evidence
- none (no recall/latency comparison done)
## Prod path
- RDS Postgres with pgvector; tune HNSW params; read replicas if needed.
