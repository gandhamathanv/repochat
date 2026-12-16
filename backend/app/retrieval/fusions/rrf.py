"""Reciprocal rank fusion: score(d) = sum over lists of 1 / (rrf_k + rank_in_list(d)).
Rank-based, so cosine similarities and ts_rank values need no calibration against each other."""

from __future__ import annotations

from collections.abc import Sequence
from functools import partial
from typing import TYPE_CHECKING
from uuid import UUID

from app.retrieval.interfaces import Fusion, fusions
from app.schemas.chunk import ScoredChunk

if TYPE_CHECKING:
    from app.container import Container


def reciprocal_rank_fusion(
    ranked_lists: Sequence[Sequence[ScoredChunk]], k: int, *, rrf_k: int
) -> list[ScoredChunk]:
    scores: dict[UUID, float] = {}
    first_seen: dict[UUID, ScoredChunk] = {}
    for ranked in ranked_lists:
        seen_in_list: set[UUID] = set()
        for rank, item in enumerate(ranked, start=1):
            cid = item.chunk.id
            if cid in seen_in_list:
                continue
            seen_in_list.add(cid)
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (rrf_k + rank)
            first_seen.setdefault(cid, item)
    order = sorted(scores, key=lambda cid: scores[cid], reverse=True)
    return [
        ScoredChunk(chunk=first_seen[cid].chunk, score=scores[cid], retriever="fused")
        for cid in order[: max(k, 0)]
    ]


@fusions.register("rrf")
def build(container: Container) -> Fusion:
    return partial(reciprocal_rank_fusion, rrf_k=container.settings.rrf_k)
