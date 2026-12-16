"""No reranking: keep the fused order, cut to ``k``."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from app.retrieval.interfaces import Reranker, rerankers
from app.schemas.chunk import ScoredChunk

if TYPE_CHECKING:
    from app.container import Container


class PassthroughReranker:
    async def rerank(self, query: str, chunks: Sequence[ScoredChunk], k: int) -> list[ScoredChunk]:
        return list(chunks[: max(k, 0)])


@rerankers.register("none")
def build(container: Container) -> Reranker:
    return PassthroughReranker()
