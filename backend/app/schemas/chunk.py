"""Domain types shared by ingestion, retrieval and generation."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

ChunkKind = Literal["code", "text", "repo_fact"]


class ChunkDraft(BaseModel):
    """A chunk as produced by a chunker or fact extractor, before it belongs to a stored repo."""

    model_config = ConfigDict(frozen=True)

    path: str
    language: str | None = None
    kind: ChunkKind = "code"
    symbol: str | None = None
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    content: str


class Chunk(ChunkDraft):
    """A stored chunk."""

    id: UUID
    repo_id: UUID
    commit_sha: str | None = None


class ScoredChunk(BaseModel):
    model_config = ConfigDict(frozen=True)

    chunk: Chunk
    score: float
    retriever: str = Field(description="which retriever produced it, e.g. vector, keyword, fused")
