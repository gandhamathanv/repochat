from uuid import uuid4

from app.retrieval.dedupe import covered_share, drop_overlapping
from app.schemas.chunk import ChunkKind, ScoredChunk
from tests.unit.generation.fakes import make_chunk, scored

REPO = uuid4()


def _hit(path: str, start: int, end: int, kind: ChunkKind = "code") -> ScoredChunk:
    return scored(make_chunk(REPO, path=path, start=start, end=end, kind=kind))


def test_covered_share_is_fraction_of_candidate_lines_inclusive() -> None:
    kept = [make_chunk(REPO, start=1, end=10)]
    assert covered_share(make_chunk(REPO, start=6, end=9), kept) == 1.0
    assert covered_share(make_chunk(REPO, start=10, end=19), kept) == 0.1


def test_covered_share_zero_for_other_path_or_disjoint_lines() -> None:
    kept = [make_chunk(REPO, start=1, end=10)]
    assert covered_share(make_chunk(REPO, path="b.py", start=1, end=10), kept) == 0.0
    assert covered_share(make_chunk(REPO, start=11, end=20), kept) == 0.0


def test_covered_share_counts_union_of_kept_ranges_once() -> None:
    kept = [make_chunk(REPO, start=1, end=10), make_chunk(REPO, start=5, end=15)]
    assert covered_share(make_chunk(REPO, start=1, end=20), kept) == 0.75


def test_drop_overlapping_removes_later_same_path_overlap() -> None:
    first, dup = _hit("a.py", 1, 10), _hit("a.py", 4, 12)
    assert drop_overlapping([first, dup], 0.5) == [first]


def test_drop_overlapping_keeps_different_paths_and_disjoint_ranges_in_order() -> None:
    hits = [_hit("a.py", 1, 10), _hit("b.py", 1, 10), _hit("a.py", 11, 20)]
    assert drop_overlapping(hits, 0.5) == hits


def test_drop_overlapping_keeps_overlap_below_ratio() -> None:
    hits = [_hit("a.py", 1, 10), _hit("a.py", 9, 18)]
    assert drop_overlapping(hits, 0.5) == hits


def test_drop_overlapping_anchor_beats_later_duplicate() -> None:
    anchor, dup, other = _hit("a.py", 1, 10), _hit("a.py", 1, 10), _hit("b.py", 1, 5)
    assert drop_overlapping([dup, other], 0.5, anchors=[anchor]) == [other]


def test_drop_overlapping_ratio_one_drops_only_contained_ranges() -> None:
    outer, inner, partial = _hit("a.py", 1, 20), _hit("a.py", 5, 8), _hit("a.py", 18, 30)
    assert drop_overlapping([outer, inner, partial], 1.0) == [outer, partial]


def test_drop_overlapping_ratio_zero_disables_dedupe() -> None:
    hits = [_hit("a.py", 1, 10), _hit("a.py", 1, 10)]
    assert drop_overlapping(hits, 0.0) == hits


def test_drop_overlapping_never_touches_repo_facts() -> None:
    tree1, tree2 = _hit("<repo>", 1, 1, "repo_fact"), _hit("<repo>", 1, 1, "repo_fact")
    code = _hit("api.py", 1, 10)
    route_fact = _hit("api.py", 3, 5, "repo_fact")
    hits = [tree1, tree2, route_fact, code]
    assert drop_overlapping(hits, 0.5) == hits


def test_drop_overlapping_small_anchor_does_not_hide_large_candidate() -> None:
    tail, whole = _hit("a.py", 111, 125), _hit("a.py", 1, 120)
    assert drop_overlapping([whole], 0.5, anchors=[tail]) == [whole]
    assert drop_overlapping([tail, whole], 0.5) == [tail, whole]


def test_drop_overlapping_large_anchor_drops_small_contained_candidate() -> None:
    whole, inner = _hit("a.py", 1, 120), _hit("a.py", 111, 125)
    assert drop_overlapping([whole, _hit("a.py", 111, 120)], 0.5) == [whole]
    assert drop_overlapping([whole, inner], 0.5) == [whole]
    assert drop_overlapping([whole, inner], 0.7) == [whole, inner]


def test_drop_overlapping_candidate_covered_by_union_of_two_kept_chunks() -> None:
    left, right, middle = _hit("a.py", 1, 10), _hit("a.py", 11, 20), _hit("a.py", 6, 15)
    assert drop_overlapping([left, right, middle], 1.0) == [left, right]
    assert drop_overlapping([left, right, middle], 0.5) == [left, right]
