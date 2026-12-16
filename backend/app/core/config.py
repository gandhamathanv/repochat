"""All runtime configuration. Every pluggable part is selected here by name
(see docs/api-contract.md and app/container.py). Values come from the environment / .env;
nothing is hardcoded elsewhere."""

from functools import lru_cache

from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class ModelSpec(BaseModel):
    """One entry of an ordered LLM pool. Limits are optional client-side budgets; when unknown,
    the router relies on 429 cooldowns only."""

    provider: str = "gemini"
    model: str
    rpm: int | None = Field(default=None, gt=0)
    tpm: int | None = Field(default=None, gt=0)
    rpd: int | None = Field(default=None, gt=0)


DEFAULT_LLM_MODELS = [
    ModelSpec(model="gemini-3.6-flash"),
    ModelSpec(model="gemini-3.8-flash"),
    ModelSpec(model="gemini-3.5-flash-lite"),
    ModelSpec(model="gemini-3.1-flash-lite"),
]
DEFAULT_REWRITE_MODELS = [
    ModelSpec(model="gemini-3.5-flash-lite"),
    ModelSpec(model="gemini-3.1-flash-lite"),
    ModelSpec(model="gemini-3.6-flash"),
]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- service ---
    log_level: str = "INFO"
    cors_origins: list[str] = ["http://localhost:5173"]
    database_url: str = "postgresql://codedocs:codedocs@db:5432/codedocs"
    db_pool_min: int = Field(default=1, ge=1)
    db_pool_max: int = Field(default=10, ge=1)
    db_connect_timeout_seconds: float = Field(default=30.0, gt=0)

    # --- LLM pool, router, balancer ---
    gemini_api_key: SecretStr | None = None
    llm_models: list[ModelSpec] = DEFAULT_LLM_MODELS
    rewrite_models: list[ModelSpec] = DEFAULT_REWRITE_MODELS
    llm_balancer: str = "priority"
    model_state_store: str = "memory"
    llm_cooldown_seconds: float = Field(default=60.0, gt=0)
    llm_timeout_seconds: float = Field(default=60.0, gt=0)
    llm_transient_retries: int = Field(default=1, ge=0, le=3)
    llm_backoff_base_seconds: float = Field(default=0.5, ge=0)
    llm_max_output_tokens: int = Field(default=2048, gt=0)
    context_window_tokens: int = Field(default=1_048_576, gt=0)

    # --- ingestion ---
    ingest_service: str = "pipeline"
    job_runner: str = "inprocess"
    file_filter: str = "gitignore_limits"
    chunker: str = "treesitter"
    fact_extractors: list[str] = ["manifests", "routes", "file_tree", "readme"]
    secret_masker: str = "regex"  # noqa: S105 - implementation name, not a secret
    repo_registry: str = "postgres"
    repos_dir: str = "/data/repos"
    max_repo_mb: int = Field(default=50, gt=0)
    max_files: int = Field(default=2000, gt=0)
    max_file_kb: int = Field(default=500, gt=0)
    max_concurrent_ingests: int = Field(default=1, ge=1)
    clone_timeout_seconds: float = Field(default=120.0, gt=0)
    chunk_max_lines: int = Field(default=120, gt=0)
    chunk_overlap_lines: int = Field(default=10, ge=0)

    # --- embeddings & retrieval ---
    embedder: str = "fastembed"
    embedding_model: str = "jinaai/jina-embeddings-v2-base-code"
    embedding_dim: int = Field(default=768, gt=0)
    embedding_batch_size: int = Field(default=8, gt=0)
    # Only the embedder input is truncated (stored chunk stays whole). Long inputs make attention
    # memory explode (quadratic in tokens) and can OOM the container.
    embedding_max_chars: int = Field(default=2000, gt=0)
    model_cache_dir: str = "/models"
    vector_store: str = "pgvector"
    keyword_index: str = "postgres_fts"
    fusion: str = "rrf"
    rrf_k: int = Field(default=60, gt=0)
    reranker: str = "none"
    retriever: str = "hybrid"
    candidate_k: int = Field(default=30, gt=0)
    top_k: int = Field(default=8, gt=0)
    # Best cosine below this (and no pin, fact or all-words keyword hit): refuse, no LLM call.
    # 0.35 is from tests/evals/relevance_sweep.py on the golden set; see ADR 0015.
    min_relevance: float = Field(default=0.35, ge=0, le=1)
    # Drop a code chunk when higher-ranked same-file chunks cover at least this fraction of its own
    # lines (1.0 = only when fully covered; 0 = off).
    dedupe_overlap_ratio: float = Field(default=0.5, ge=0, le=1)
    repo_facts_source: str = "postgres"
    repo_files: str = "postgres"
    max_mentions: int = Field(default=5, gt=0)
    # Budget of pinned (@-mentioned) sources per answer; unset = top_k // 2 (at least 1).
    mention_max_chunks: int | None = Field(default=None, gt=0)

    # --- generation & guardrails ---
    chat_pipeline: str = "langgraph"
    query_rewriter: str = "llm"
    prompt_version: str = "v1"
    input_guards: list[str] = ["length", "injection_hint"]
    output_guards: list[str] = ["citation_check"]
    max_messages: int = Field(default=50, gt=0)
    max_message_chars: int = Field(default=4000, gt=0)
    history_turns: int = Field(default=6, ge=0)
    context_token_budget: int = Field(default=12_000, gt=0)
    max_snippet_chars: int = Field(default=4000, gt=0)

    # --- usage tracking ---
    usage_store: str = "postgres"


@lru_cache
def get_settings() -> Settings:
    return Settings()
