from uuid import uuid4

from app.retrieval.fusions.rrf import reciprocal_rank_fusion
from app.retrieval.interfaces import KEYWORD_ALL_WORDS, KEYWORD_ANY_TERM
from app.retrieval.rerankers.none import PassthroughReranker
from app.retrieval.retrievers.hybrid import (
    HybridConfig,
    HybridRetriever,
    default_max_facts_first,
    default_max_pinned,
)
from app.schemas.chat import Mention
from app.schemas.chunk import ScoredChunk
from tests.unit.generation.fakes import (
    FakeEmbedder,
    FakeKeywordIndex,
    FakeRepoFacts,
    FakeRepoFiles,
    FakeVectorStore,
    make_chunk,
    scored,
)

REPO = uuid4()


def _retriever(
    vector: list[ScoredChunk],
    keyword: list[ScoredChunk],
    facts: FakeRepoFacts | None = None,
    min_relevance: float = 0.0,
    files: FakeRepoFiles | None = None,
    dedupe_overlap_ratio: float = 0.5,
) -> HybridRetriever:
    return HybridRetriever(
        embedder=FakeEmbedder(),
        vector_store=FakeVectorStore(vector),
        keyword_index=FakeKeywordIndex(keyword),
        fusion=lambda lists, k: reciprocal_rank_fusion(lists, k, rrf_k=60),
        reranker=PassthroughReranker(),
        repo_facts=facts or FakeRepoFacts([]),
        repo_files=files or FakeRepoFiles(),
        config=HybridConfig(
            candidate_k=10,
            min_relevance=min_relevance,
            max_facts_first=2,
            max_pinned=2,
            dedupe_overlap_ratio=dedupe_overlap_ratio,
        ),
    )


async def test_hybrid_fuses_both_legs_and_cuts_to_k() -> None:
    a, b, c = (make_chunk(REPO, path=p) for p in ("a.py", "b.py", "c.py"))
    retriever = _retriever([scored(a), scored(b)], [scored(b, 3.0, "keyword"), scored(c)])
    result = await retriever.retrieve(REPO, "query", 2)
    assert [r.chunk.path for r in result] == ["b.py", "a.py"]


async def test_hybrid_puts_repo_facts_first_for_endpoint_intent() -> None:
    code = make_chunk(REPO, path="app/users.py")
    fact = make_chunk(REPO, path="routes", kind="repo_fact", symbol="routes")
    facts = FakeRepoFacts([scored(fact, 0.5, "repo_fact")])
    retriever = _retriever([scored(code)], [scored(fact, 1.0, "keyword")], facts)
    result = await retriever.retrieve(REPO, "what endpoints exist", 5, "endpoints")
    assert [r.chunk.path for r in result] == ["routes", "app/users.py"]
    assert facts.calls == ["endpoints"]


async def test_hybrid_skips_facts_for_code_intent() -> None:
    facts = FakeRepoFacts([scored(make_chunk(REPO, kind="repo_fact"))])
    retriever = _retriever([scored(make_chunk(REPO))], [], facts)
    await retriever.retrieve(REPO, "how does main work", 5, "code")
    assert facts.calls == []


async def test_hybrid_below_threshold_without_keyword_hits_returns_empty() -> None:
    retriever = _retriever([scored(make_chunk(REPO), 0.2)], [], min_relevance=0.5)
    assert await retriever.retrieve(REPO, "unrelated", 5) == []


async def test_hybrid_all_words_keyword_hit_survives_threshold() -> None:
    chunk = make_chunk(REPO)
    strong = scored(chunk, 1.0, KEYWORD_ALL_WORDS)
    retriever = _retriever([scored(chunk, 0.2)], [strong], min_relevance=0.5)
    result = await retriever.retrieve(REPO, "main", 5)
    assert [r.chunk.id for r in result] == [chunk.id]


async def test_hybrid_any_term_keyword_hits_below_threshold_return_empty() -> None:
    chunk = make_chunk(REPO)
    weak = scored(chunk, 1.0, KEYWORD_ANY_TERM)
    retriever = _retriever([scored(chunk, 0.2)], [weak], min_relevance=0.5)
    assert await retriever.retrieve(REPO, "what is the weather today", 5) == []


async def test_hybrid_any_term_keyword_hits_pass_when_cosine_meets_threshold() -> None:
    chunk = make_chunk(REPO)
    weak = scored(chunk, 1.0, KEYWORD_ANY_TERM)
    retriever = _retriever([scored(chunk, 0.5)], [weak], min_relevance=0.5)
    assert [r.chunk.id for r in await retriever.retrieve(REPO, "main", 5)] == [chunk.id]


async def test_hybrid_zero_score_facts_do_not_pass_the_gate() -> None:
    fact = make_chunk(REPO, path="routes", kind="repo_fact")
    facts = FakeRepoFacts([scored(fact, 0.0, "repo_fact")])
    weak = scored(make_chunk(REPO), 1.0, KEYWORD_ANY_TERM)
    retriever = _retriever([scored(make_chunk(REPO), 0.2)], [weak], facts, min_relevance=0.5)
    assert await retriever.retrieve(REPO, "stripe endpoints", 5, "endpoints") == []


async def test_hybrid_zero_score_facts_still_used_when_gate_passes_otherwise() -> None:
    fact = make_chunk(REPO, path="routes", kind="repo_fact")
    facts = FakeRepoFacts([scored(fact, 0.0, "repo_fact")])
    retriever = _retriever([scored(make_chunk(REPO), 0.6)], [], facts, min_relevance=0.5)
    result = await retriever.retrieve(REPO, "what endpoints exist", 5, "endpoints")
    assert result[0].chunk.id == fact.id


async def test_hybrid_facts_survive_threshold_without_keyword_hits() -> None:
    fact = make_chunk(REPO, path="routes", kind="repo_fact")
    facts = FakeRepoFacts([scored(fact, 0.1, "repo_fact")])
    retriever = _retriever([scored(make_chunk(REPO), 0.2)], [], facts, min_relevance=0.5)
    result = await retriever.retrieve(REPO, "what endpoints exist", 5, "endpoints")
    assert result[0].chunk.id == fact.id


async def test_hybrid_nothing_found_returns_empty() -> None:
    assert await _retriever([], []).retrieve(REPO, "anything", 5) == []


def test_default_max_facts_first_is_a_third_of_top_k_at_least_one() -> None:
    assert default_max_facts_first(8) == 2
    assert default_max_facts_first(1) == 1


FILE = Mention(kind="file", path="api/tokens.py")
FOLDER = Mention(kind="folder", path="api")


async def test_pinned_chunks_come_first_then_facts_then_fused_without_duplicates() -> None:
    pinned = make_chunk(REPO, path="api/tokens.py")
    fact = make_chunk(REPO, path="routes", kind="repo_fact")
    other = make_chunk(REPO, path="other.py")
    files = FakeRepoFiles([scored(pinned, 0.8, "pinned")])
    retriever = _retriever(
        [scored(other), scored(pinned)],
        [scored(pinned, 2.0, "keyword")],
        FakeRepoFacts([scored(fact, 1.0, "keyword")]),
        files=files,
    )
    result = await retriever.retrieve(REPO, "refresh", 5, "endpoints", [FILE])
    assert [r.chunk.path for r in result] == ["api/tokens.py", "routes", "other.py"]


async def test_mentions_split_into_files_and_folder_prefixes_within_budget() -> None:
    chunks = [scored(make_chunk(REPO, path=f"api/f{i}.py"), 0.9 - i / 10) for i in range(4)]
    files = FakeRepoFiles(chunks)
    retriever = _retriever([scored(make_chunk(REPO, path="x.py"))], [], files=files)
    result = await retriever.retrieve(REPO, "q", 4, "code", [FILE, FOLDER])
    assert files.calls == [(["api/tokens.py"], ["api/"], 2)]
    assert [r.chunk.path for r in result] == ["api/f0.py", "api/f1.py", "x.py"]


async def test_pinned_budget_never_exceeds_k() -> None:
    chunks = [scored(make_chunk(REPO, path=f"api/f{i}.py")) for i in range(2)]
    files = FakeRepoFiles(chunks)
    result = await _retriever([], [], files=files).retrieve(REPO, "q", 1, "code", [FOLDER])
    assert files.calls[0][2] == 1
    assert [r.chunk.path for r in result] == ["api/f0.py"]


async def test_pinned_chunks_bypass_the_relevance_gate() -> None:
    files = FakeRepoFiles([scored(make_chunk(REPO, path="api/tokens.py"), 0.1, "pinned")])
    retriever = _retriever([scored(make_chunk(REPO), 0.2)], [], min_relevance=0.5, files=files)
    result = await retriever.retrieve(REPO, "unrelated", 5, "code", [FILE])
    assert result[0].chunk.path == "api/tokens.py"


async def test_mention_matching_nothing_falls_back_to_normal_gate() -> None:
    files = FakeRepoFiles([])
    retriever = _retriever([scored(make_chunk(REPO), 0.2)], [], min_relevance=0.5, files=files)
    assert await retriever.retrieve(REPO, "unrelated", 5, "code", [FILE]) == []


async def test_no_mentions_never_queries_repo_files() -> None:
    files = FakeRepoFiles([scored(make_chunk(REPO, path="api/tokens.py"))])
    result = await _retriever([scored(make_chunk(REPO))], [], files=files).retrieve(REPO, "q", 3)
    assert files.calls == []
    assert [r.chunk.path for r in result] == ["app/main.py"]


def test_default_max_pinned_is_half_of_top_k_at_least_one() -> None:
    assert (default_max_pinned(8), default_max_pinned(1)) == (4, 1)


async def test_every_mention_gets_a_slot_even_above_the_budget() -> None:
    files = FakeRepoFiles([scored(make_chunk(REPO, path=f"f{i}.py")) for i in range(5)])
    mentions = [Mention(kind="file", path=f"f{i}.py") for i in range(5)]
    result = await _retriever([], [], files=files).retrieve(REPO, "q", 8, "code", mentions)
    assert files.calls[0][2] == 5
    assert len(result) == 5


async def test_hybrid_drops_same_file_overlapping_chunk_before_top_k() -> None:
    first = make_chunk(REPO, start=1, end=20)
    dup = make_chunk(REPO, start=5, end=20)
    other = make_chunk(REPO, path="b.py")
    retriever = _retriever([scored(first), scored(dup), scored(other)], [])
    result = await retriever.retrieve(REPO, "q", 2)
    assert [r.chunk.id for r in result] == [first.id, other.id]


async def test_hybrid_pinned_chunk_beats_later_overlapping_duplicate() -> None:
    pinned = make_chunk(REPO, path="api/tokens.py", start=1, end=10)
    dup = make_chunk(REPO, path="api/tokens.py", start=2, end=10)
    files = FakeRepoFiles([scored(pinned, 0.8, "pinned")])
    retriever = _retriever([scored(dup)], [], files=files)
    result = await retriever.retrieve(REPO, "q", 5, "code", [FILE])
    assert [r.chunk.id for r in result] == [pinned.id]


async def test_hybrid_dedupe_ratio_zero_keeps_overlapping_chunks() -> None:
    first, dup = make_chunk(REPO, start=1, end=20), make_chunk(REPO, start=1, end=20)
    retriever = _retriever([scored(first), scored(dup)], [], dedupe_overlap_ratio=0.0)
    assert len(await retriever.retrieve(REPO, "q", 5)) == 2
