"""Hybrid retrieval: dense (vector) + keyword search in parallel, merged by the configured fusion,
with repo facts put first for endpoint / dependency / structure questions.

Mentions: chunks of ``@``-mentioned files and folders are pinned ahead of everything else (up to
``max_pinned``, but every mention gets at least one slot) and the normal legs fill the rest.

Relevance gate: fused scores are rank-based (RRF ~ 1/(60+rank)), so ``min_relevance`` is compared
with the best *cosine* score of the vector leg instead. We return nothing (and the pipeline refuses
without calling the LLM) unless at least one holds: a mention pinned chunks; a repo fact matched
the query text (score > 0; zero-score facts are still used as context but do not pass); the keyword
leg matched every word of the question (``KEYWORD_ALL_WORDS``); or the best cosine is
>= ``min_relevance``. Keyword hits from the any-term top-up alone do not pass: almost any
question shares some word with the code.

Dedupe: after fusion and facts-first ordering, a code chunk whose lines mostly repeat a
higher-ranked chunks of the same file (pinned ones included) is dropped before the reranker / top-k
cut, so near-duplicate windows do not crowd out other sources (see ``app/retrieval/dedupe.py``)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING
from uuid import UUID

from app.retrieval.dedupe import drop_overlapping
from app.retrieval.interfaces import (
    KEYWORD_ALL_WORDS,
    Embedder,
    Fusion,
    KeywordIndex,
    QueryIntent,
    RepoFactsSource,
    Reranker,
    Retriever,
    VectorStore,
    retrievers,
)
from app.schemas.chat import Mention
from app.schemas.chunk import ScoredChunk
from app.storage.interfaces import RepoFiles

if TYPE_CHECKING:
    from app.container import Container

logger = logging.getLogger(__name__)

FACT_INTENTS: frozenset[QueryIntent] = frozenset({"endpoints", "dependencies", "structure"})


@dataclass(frozen=True)
class HybridConfig:
    candidate_k: int
    min_relevance: float
    max_facts_first: int
    max_pinned: int
    dedupe_overlap_ratio: float


class HybridRetriever:
    def __init__(
        self,
        *,
        embedder: Embedder,
        vector_store: VectorStore,
        keyword_index: KeywordIndex,
        fusion: Fusion,
        reranker: Reranker,
        repo_facts: RepoFactsSource,
        repo_files: RepoFiles,
        config: HybridConfig,
    ) -> None:
        self._embedder = embedder
        self._vectors = vector_store
        self._keywords = keyword_index
        self._fusion = fusion
        self._reranker = reranker
        self._repo_facts = repo_facts
        self._repo_files = repo_files
        self._config = config

    async def retrieve(
        self,
        repo_id: UUID,
        query: str,
        k: int,
        intent: QueryIntent = "code",
        mentions: Sequence[Mention] = (),
    ) -> list[ScoredChunk]:
        n = self._config.candidate_k
        vector = await asyncio.to_thread(self._embedder.embed_query, query)
        vector_hits, keyword_hits, facts, pinned = await asyncio.gather(
            self._vectors.query(repo_id, vector, n),
            self._keywords.query(repo_id, query, n),
            self._facts(repo_id, query, intent),
            self._pinned(repo_id, vector, mentions, k),
        )
        best_cosine = max((h.score for h in vector_hits), default=None)
        strong_keyword = any(h.retriever == KEYWORD_ALL_WORDS for h in keyword_hits)
        fact_matched = any(f.score > 0 for f in facts)
        if not (pinned or fact_matched or strong_keyword or self._relevant(best_cosine)):
            logger.info(
                "retrieval below relevance threshold",
                extra={
                    "best_cosine": best_cosine,
                    "min_relevance": self._config.min_relevance,
                    "strong_keyword": strong_keyword,
                    "fact_matched": fact_matched,
                    "keyword_hits": len(keyword_hits),
                },
            )
            return []
        fused = self._fusion([vector_hits, keyword_hits], n)
        pinned_ids = {p.chunk.id for p in pinned}
        rest = drop_overlapping(
            _facts_first(facts, [c for c in fused if c.chunk.id not in pinned_ids]),
            self._config.dedupe_overlap_ratio,
            anchors=pinned,
        )
        remaining = k - len(pinned)
        reranked = await self._reranker.rerank(query, rest, remaining) if remaining > 0 else []
        result = [*pinned, *reranked]
        logger.debug(
            "retrieved",
            extra={
                "intent": intent,
                "vector_hits": len(vector_hits),
                "keyword_hits": len(keyword_hits),
                "facts": len(facts),
                "pinned": len(pinned),
                "best_cosine": best_cosine,
                "strong_keyword": strong_keyword,
                "returned": len(result),
            },
        )
        return result

    def _relevant(self, best_cosine: float | None) -> bool:
        return best_cosine is not None and best_cosine >= self._config.min_relevance

    async def _pinned(
        self, repo_id: UUID, vector: list[float], mentions: Sequence[Mention], k: int
    ) -> list[ScoredChunk]:
        if not mentions:
            return []
        files = [m.path for m in mentions if m.kind == "file"]
        prefixes = [f"{m.path}/" for m in mentions if m.kind == "folder"]
        # Every mention gets at least one slot, even above the budget (never more than k).
        limit = min(k, max(self._config.max_pinned, len(mentions)))
        return await self._repo_files.chunks_for(repo_id, files, prefixes, vector, limit)

    async def _facts(self, repo_id: UUID, query: str, intent: QueryIntent) -> list[ScoredChunk]:
        if intent not in FACT_INTENTS:
            return []
        return await self._repo_facts(repo_id, query, intent, self._config.max_facts_first)


def _facts_first(facts: list[ScoredChunk], fused: list[ScoredChunk]) -> list[ScoredChunk]:
    fact_ids = {f.chunk.id for f in facts}
    return [*facts, *(c for c in fused if c.chunk.id not in fact_ids)]


def default_max_pinned(top_k: int) -> int:
    """Up to half of the answer's sources may be pinned by mentions (at least one)."""
    return max(1, top_k // 2)


def default_max_facts_first(top_k: int) -> int:
    """Up to a third of the answer's sources may be repo facts (at least one)."""
    return max(1, top_k // 3)


@retrievers.register("hybrid")
def build(container: Container) -> Retriever:
    s = container.settings
    return HybridRetriever(
        embedder=container.embedder,
        vector_store=container.vector_store,
        keyword_index=container.keyword_index,
        fusion=container.fusion,
        reranker=container.reranker,
        repo_facts=container.repo_facts,
        repo_files=container.repo_files,
        config=HybridConfig(
            candidate_k=s.candidate_k,
            min_relevance=s.min_relevance,
            max_facts_first=default_max_facts_first(s.top_k),
            max_pinned=s.mention_max_chunks or default_max_pinned(s.top_k),
            dedupe_overlap_ratio=s.dedupe_overlap_ratio,
        ),
    )
