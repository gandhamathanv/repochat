from uuid import uuid4

import pytest

from app.retrieval.fusions.rrf import reciprocal_rank_fusion
from tests.unit.generation.fakes import make_chunk, scored


def test_rrf_scores_sum_reciprocal_ranks() -> None:
    repo = uuid4()
    a, b, c = (make_chunk(repo, path=p) for p in ("a.py", "b.py", "c.py"))
    fused = reciprocal_rank_fusion([[scored(a), scored(b)], [scored(b), scored(c)]], 10, rrf_k=60)
    assert [f.chunk.path for f in fused] == ["b.py", "a.py", "c.py"]
    assert fused[0].score == pytest.approx(1 / 62 + 1 / 61)
    assert fused[1].score == pytest.approx(1 / 61)
    assert all(f.retriever == "fused" for f in fused)


def test_rrf_dedupes_by_chunk_id_and_respects_k() -> None:
    repo = uuid4()
    a, b = make_chunk(repo, path="a.py"), make_chunk(repo, path="b.py")
    fused = reciprocal_rank_fusion([[scored(a), scored(a), scored(b)], [scored(a)]], 1, rrf_k=60)
    assert len(fused) == 1
    assert fused[0].chunk.id == a.id
    assert fused[0].score == pytest.approx(2 / 61)


def test_rrf_empty_lists_returns_empty() -> None:
    assert reciprocal_rank_fusion([[], []], 5, rrf_k=60) == []
