"""Fakes for the retrieval / generation / usage tests (no network, deterministic)."""

import hashlib
from collections.abc import AsyncIterator, Sequence
from uuid import UUID, uuid4

from app.core.errors import LLMError
from app.llm.interfaces import LLMEvent, LLMUsage, ServedBy, TextDelta
from app.retrieval.interfaces import QueryIntent, Vector
from app.schemas.chat import Attempt, ChatMessage, Mention
from app.schemas.chunk import Chunk, ChunkKind, ScoredChunk
from app.schemas.repo import FileContent, RepoFile

DIM = 8
DEFAULT_USAGE = LLMUsage(input_tokens=100, output_tokens=20)


def make_chunk(
    repo_id: UUID,
    path: str = "app/main.py",
    content: str = "def main():\n    return 1\n",
    *,
    kind: ChunkKind = "code",
    symbol: str | None = "main",
    start: int = 1,
    end: int = 2,
    commit_sha: str | None = None,
) -> Chunk:
    return Chunk(
        id=uuid4(),
        repo_id=repo_id,
        path=path,
        language="python",
        kind=kind,
        symbol=symbol,
        start_line=start,
        end_line=end,
        content=content,
        commit_sha=commit_sha,
    )


def scored(chunk: Chunk, score: float = 0.9, retriever: str = "vector") -> ScoredChunk:
    return ScoredChunk(chunk=chunk, score=score, retriever=retriever)


def hash_vector(text: str, dim: int = DIM) -> Vector:
    digest = hashlib.sha256(text.encode()).digest()
    return [b / 255 + 0.01 for b in digest[:dim]]


class FakeEmbedder:
    def __init__(self, dim: int = DIM) -> None:
        self._dim = dim
        self.queries: list[str] = []

    @property
    def dim(self) -> int:
        return self._dim

    def embed_documents(self, texts: Sequence[str]) -> list[Vector]:
        return [hash_vector(t, self._dim) for t in texts]

    def embed_query(self, text: str) -> Vector:
        self.queries.append(text)
        return hash_vector(text, self._dim)


class FakeVectorStore:
    def __init__(self, hits: list[ScoredChunk]) -> None:
        self.hits = hits

    async def replace(
        self, repo_id: UUID, chunks: Sequence[Chunk], vectors: Sequence[Vector]
    ) -> None:
        return None

    async def query(self, repo_id: UUID, vector: Vector, k: int) -> list[ScoredChunk]:
        return self.hits[:k]

    async def delete(self, repo_id: UUID) -> None:
        return None


class FakeKeywordIndex:
    def __init__(self, hits: list[ScoredChunk]) -> None:
        self.hits = hits

    async def index(self, repo_id: UUID, chunks: Sequence[Chunk]) -> None:
        return None

    async def query(self, repo_id: UUID, text: str, k: int) -> list[ScoredChunk]:
        return self.hits[:k]

    async def delete(self, repo_id: UUID) -> None:
        return None


class FakeRepoFacts:
    def __init__(self, facts: list[ScoredChunk]) -> None:
        self.facts = facts
        self.calls: list[QueryIntent] = []

    async def __call__(
        self, repo_id: UUID, question: str, intent: QueryIntent, limit: int
    ) -> list[ScoredChunk]:
        self.calls.append(intent)
        return self.facts[:limit]


class FakeRepoFiles:
    """Serves ``pinned`` for any mention lookup and records what was asked."""

    def __init__(
        self, pinned: list[ScoredChunk] | None = None, files: list[RepoFile] | None = None
    ) -> None:
        self.pinned = pinned or []
        self.files = files or []
        self.contents: dict[UUID, dict[str, FileContent]] = {}
        self.calls: list[tuple[list[str], list[str], int]] = []

    async def list_files(self, repo_id: UUID) -> list[RepoFile]:
        return self.files

    async def replace_contents(self, repo_id: UUID, files: Sequence[FileContent]) -> None:
        self.contents[repo_id] = {f.path: f for f in files}

    async def get_content(self, repo_id: UUID, path: str) -> FileContent | None:
        return self.contents.get(repo_id, {}).get(path)

    async def chunks_for(
        self,
        repo_id: UUID,
        files: Sequence[str],
        folder_prefixes: Sequence[str],
        vector: list[float],
        limit: int,
    ) -> list[ScoredChunk]:
        self.calls.append((list(files), list(folder_prefixes), limit))
        return self.pinned[:limit]


class FakeRetriever:
    def __init__(self, chunks: list[ScoredChunk]) -> None:
        self.chunks = chunks
        self.calls: list[tuple[str, QueryIntent]] = []
        self.mentions_seen: list[Sequence[Mention]] = []

    async def retrieve(
        self,
        repo_id: UUID,
        query: str,
        k: int,
        intent: QueryIntent = "code",
        mentions: Sequence[Mention] = (),
    ) -> list[ScoredChunk]:
        self.calls.append((query, intent))
        self.mentions_seen.append(mentions)
        return self.chunks[:k]


class FakeLLM:
    """Scripted ``LLMClient``: yields ServedBy, the deltas, then LLMUsage — or raises."""

    def __init__(
        self,
        deltas: Sequence[str] = ("Hello", " world [1]"),
        *,
        model: str = "fake-model",
        usage: LLMUsage | None = DEFAULT_USAGE,
        error: LLMError | None = None,
        error_after: int = 0,
    ) -> None:
        self.deltas = list(deltas)
        self.model = model
        self.usage = usage
        self.error = error
        self.error_after = error_after
        self.calls: list[tuple[str, list[ChatMessage], str]] = []

    async def stream(
        self, system: str, messages: Sequence[ChatMessage], *, step: str
    ) -> AsyncIterator[LLMEvent]:
        self.calls.append((system, list(messages), step))
        if self.error is not None and self.error_after == 0:
            raise self.error
        yield ServedBy(model=self.model, attempts=[Attempt(model=self.model, outcome="ok")])
        for i, delta in enumerate(self.deltas):
            if self.error is not None and i == self.error_after:
                raise self.error
            yield TextDelta(delta)
        if self.usage is not None:
            yield self.usage
