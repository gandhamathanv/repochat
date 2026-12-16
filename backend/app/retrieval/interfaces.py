from collections.abc import Callable, Sequence
from typing import Literal, Protocol
from uuid import UUID

from app.core.registry import Registry
from app.schemas.chat import Mention
from app.schemas.chunk import Chunk, ScoredChunk

Vector = list[float]
QueryIntent = Literal["code", "endpoints", "dependencies", "structure"]


class Embedder(Protocol):
    """CPU/remote embedding model. Sync by design; callers run it via ``asyncio.to_thread``."""

    @property
    def dim(self) -> int: ...

    def embed_documents(self, texts: Sequence[str]) -> list[Vector]: ...

    def embed_query(self, text: str) -> Vector: ...


class VectorStore(Protocol):
    """Owns chunk persistence + vector search."""

    async def replace(
        self, repo_id: UUID, chunks: Sequence[Chunk], vectors: Sequence[Vector]
    ) -> None:
        """Atomically replace all chunks of ``repo_id``."""
        ...

    async def query(self, repo_id: UUID, vector: Vector, k: int) -> list[ScoredChunk]: ...

    async def delete(self, repo_id: UUID) -> None: ...


# ``ScoredChunk.retriever`` labels of keyword hits: every word of the question matched (a strong
# signal that passes the relevance gate) vs. only some terms matched (OR fallback; does not).
KEYWORD_ALL_WORDS = "keyword"
KEYWORD_ANY_TERM = "keyword_any"


class KeywordIndex(Protocol):
    async def index(self, repo_id: UUID, chunks: Sequence[Chunk]) -> None:
        """Build/refresh the index (no-op for Postgres full-text: the column is generated)."""
        ...

    async def query(self, repo_id: UUID, text: str, k: int) -> list[ScoredChunk]: ...

    async def delete(self, repo_id: UUID) -> None: ...


# Merge several ranked lists into one, keeping at most ``k``.
Fusion = Callable[[Sequence[Sequence[ScoredChunk]], int], list[ScoredChunk]]


class Reranker(Protocol):
    async def rerank(
        self, query: str, chunks: Sequence[ScoredChunk], k: int
    ) -> list[ScoredChunk]: ...


class RepoFactsSource(Protocol):
    """Repo-fact chunks (routes, manifests, file tree, README) that best match a question."""

    async def __call__(
        self, repo_id: UUID, question: str, intent: QueryIntent, limit: int
    ) -> list[ScoredChunk]: ...


class Retriever(Protocol):
    async def retrieve(
        self,
        repo_id: UUID,
        query: str,
        k: int,
        intent: QueryIntent = "code",
        mentions: Sequence[Mention] = (),
    ) -> list[ScoredChunk]:
        """Best ``k`` chunks. Chunks of the ``mentions`` (files / folders) come first, always."""
        ...


embedders: Registry[Embedder] = Registry("embedder", "app.retrieval.embedders")
vector_stores: Registry[VectorStore] = Registry("vector store", "app.retrieval.vector_stores")
keyword_indexes: Registry[KeywordIndex] = Registry("keyword index", "app.retrieval.keyword_indexes")
fusions: Registry[Fusion] = Registry("fusion", "app.retrieval.fusions")
rerankers: Registry[Reranker] = Registry("reranker", "app.retrieval.rerankers")
retrievers: Registry[Retriever] = Registry("retriever", "app.retrieval.retrievers")
repo_facts_sources: Registry[RepoFactsSource] = Registry(
    "repo facts source", "app.retrieval.repo_facts_sources"
)
