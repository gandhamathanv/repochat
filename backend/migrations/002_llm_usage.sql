-- One row per LLM call (step) of a chat request.
CREATE TABLE llm_usage (
    id             bigserial PRIMARY KEY,
    request_id     text NOT NULL,
    repo_id        uuid REFERENCES repos(id) ON DELETE SET NULL,
    step           text NOT NULL,
    model          text NOT NULL,
    input_tokens   integer NOT NULL DEFAULT 0,
    output_tokens  integer NOT NULL DEFAULT 0,
    total_tokens   integer NOT NULL DEFAULT 0,
    estimated      boolean NOT NULL DEFAULT false,
    latency_ms     integer,
    attempts       jsonb NOT NULL DEFAULT '[]'::jsonb,
    created_at     timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX llm_usage_request_idx ON llm_usage (request_id);
CREATE INDEX llm_usage_repo_created_idx ON llm_usage (repo_id, created_at);
