-- Repos, chunks and vectors. Vectors live in chunks.embedding (pgvector).
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE repos (
    id           uuid PRIMARY KEY,
    name         text NOT NULL,
    source       text NOT NULL CHECK (source IN ('github', 'zip')),
    url          text,
    commit_sha   text,
    status       text NOT NULL CHECK (status IN ('queued','fetching','parsing','embedding','ready','failed')),
    progress     real NOT NULL DEFAULT 0 CHECK (progress >= 0 AND progress <= 1),
    file_count   integer NOT NULL DEFAULT 0,
    chunk_count  integer NOT NULL DEFAULT 0,
    error        text,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE chunks (
    id          uuid PRIMARY KEY,
    repo_id     uuid NOT NULL REFERENCES repos(id) ON DELETE CASCADE,
    path        text NOT NULL,
    language    text,
    kind        text NOT NULL CHECK (kind IN ('code', 'text', 'repo_fact')),
    symbol      text,
    start_line  integer NOT NULL,
    end_line    integer NOT NULL,
    content     text NOT NULL,
    commit_sha  text,
    embedding   vector({{EMBEDDING_DIM}}) NOT NULL,
    tsv         tsvector GENERATED ALWAYS AS (
                    setweight(to_tsvector('simple', coalesce(symbol, '') || ' ' || path), 'A') ||
                    setweight(to_tsvector('simple', content), 'B')
                ) STORED
);

CREATE INDEX chunks_repo_id_idx ON chunks (repo_id);
CREATE INDEX chunks_embedding_hnsw_idx ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX chunks_tsv_idx ON chunks USING gin (tsv);
