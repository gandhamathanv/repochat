"""Fakes for the ingest pipeline: in-memory registry, deterministic embedder, recording stores."""

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.core.config import Settings
from app.retrieval.interfaces import Vector
from app.schemas.chunk import Chunk, ScoredChunk
from app.schemas.repo import Repo, RepoSourceKind


class FakeRegistry:
    def __init__(self) -> None:
        self.repos: dict[UUID, Repo] = {}
        self.updates: list[dict[str, Any]] = []

    async def create(self, *, name: str, source: RepoSourceKind, url: str | None) -> Repo:
        now = datetime.now(UTC)
        repo = Repo(
            id=uuid4(),
            name=name,
            source=source,
            url=url,
            status="queued",
            progress=0,
            created_at=now,
            updated_at=now,
        )
        self.repos[repo.id] = repo
        return repo

    async def get(self, repo_id: UUID) -> Repo | None:
        return self.repos.get(repo_id)

    async def list(self) -> list[Repo]:
        return list(self.repos.values())

    async def update(self, repo_id: UUID, **fields: Any) -> None:
        provided = {k: v for k, v in fields.items() if v is not None}
        self.updates.append(provided)
        self.repos[repo_id] = self.repos[repo_id].model_copy(update=provided)

    async def delete(self, repo_id: UUID) -> bool:
        return self.repos.pop(repo_id, None) is not None


class FakeEmbedder:
    dim = 4

    def __init__(self) -> None:
        self.calls: list[int] = []

    def embed_documents(self, texts: Sequence[str]) -> list[Vector]:
        self.calls.append(len(texts))
        return [self.embed_query(t) for t in texts]

    def embed_query(self, text: str) -> Vector:
        digest = hashlib.sha256(text.encode()).digest()
        return [b / 255 for b in digest[: self.dim]]


@dataclass
class FakeVectorStore:
    stored: dict[UUID, tuple[list[Chunk], list[Vector]]] = field(default_factory=dict)
    fail: bool = False

    async def replace(
        self, repo_id: UUID, chunks: Sequence[Chunk], vectors: Sequence[Vector]
    ) -> None:
        if self.fail:
            raise RuntimeError("database exploded")
        self.stored[repo_id] = (list(chunks), list(vectors))

    async def query(self, repo_id: UUID, vector: Vector, k: int) -> list[ScoredChunk]:
        return []

    async def delete(self, repo_id: UUID) -> None:
        self.stored.pop(repo_id, None)


@dataclass
class FakeKeywordIndex:
    indexed: dict[UUID, int] = field(default_factory=dict)

    async def index(self, repo_id: UUID, chunks: Sequence[Chunk]) -> None:
        self.indexed[repo_id] = len(chunks)

    async def query(self, repo_id: UUID, text: str, k: int) -> list[ScoredChunk]:
        return []

    async def delete(self, repo_id: UUID) -> None:
        self.indexed.pop(repo_id, None)


@pytest.fixture
def ingest_settings(settings: Settings, tmp_path: Path) -> Settings:
    return settings.model_copy(
        update={"repos_dir": str(tmp_path / "repos"), "embedding_batch_size": 3}
    )
