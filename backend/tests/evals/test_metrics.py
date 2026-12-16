"""Offline unit tests for the eval metrics and the SSE parser (not marked `eval`)."""

import pytest

from tests.evals import metrics as m
from tests.evals.metrics import ItemResult


def test_hit_at_k_respects_cutoff() -> None:
    paths = ["a.py", "b.py", "c.py"]
    assert m.hit_at_k(["c.py"], paths, 3)
    assert not m.hit_at_k(["c.py"], paths, 2)


def test_hit_at_k_no_sources_is_miss() -> None:
    assert not m.hit_at_k(["a.py"], [], 5)


@pytest.mark.parametrize(
    ("paths", "expected"),
    [(["a.py", "b.py"], 1.0), (["x.py", "b.py"], 0.5), (["x.py", "y.py"], 0.0), ([], 0.0)],
)
def test_reciprocal_rank_uses_first_expected_path(paths: list[str], expected: float) -> None:
    assert m.reciprocal_rank(["a.py", "b.py"], paths) == expected


def test_cited_numbers_parses_single_and_grouped() -> None:
    assert m.cited_numbers("See [1] and [2, 3]; array[idx] is not one.") == {1, 2, 3}


def test_citations_valid_rejects_unknown_number() -> None:
    assert m.citations_valid("Uses [1][2].", [1, 2, 3])
    assert not m.citations_valid("Uses [1][4].", [1, 2, 3])


def test_is_refusal_detects_phrase_with_curly_apostrophe() -> None:
    assert m.is_refusal("I don’t know from the indexed code. Try rephrasing.", False)
    assert m.is_refusal("anything", True)
    assert not m.is_refusal("It lives in api/posts.py [1].", False)


def test_refusal_correct_both_directions() -> None:
    assert m.refusal_correct(False, "I don't know from the indexed code.", True)
    assert not m.refusal_correct(False, "It uses Redux [1].", False)
    assert m.refusal_correct(True, "In api/posts.py [1].", False)
    assert not m.refusal_correct(True, "", True)


def test_keyword_recall_is_case_insensitive_and_none_without_keywords() -> None:
    assert m.keyword_recall("Uses PyJWT and Flask", ["pyjwt", "flask", "redis", "x"]) == 0.5
    assert m.keyword_recall("anything", []) is None


def test_fabricated_paths_flags_only_unretrieved_files() -> None:
    answer = "See api/users.py and posts.py, also `api/missing.py`."
    assert m.fabricated_paths(answer, ["api/users.py", "api/posts.py"]) == ["api/missing.py"]


def test_served_by_fallback_when_first_attempt_not_ok() -> None:
    assert m.served_by_fallback([{"model": "a", "outcome": "rate_limited"}, {"outcome": "ok"}])
    assert not m.served_by_fallback([{"model": "a", "outcome": "ok"}])
    assert not m.served_by_fallback([])


def _result(**overrides: object) -> ItemResult:
    base = {
        "id": "x",
        "category": "where",
        "answerable": True,
        "answer": "In api/a.py [1].",
        "source_paths": ["api/a.py"],
        "source_numbers": [1],
        "expected_paths": ["api/a.py"],
        "expected_keywords": ["api/a.py"],
        "model": "gem",
        "latency_s": 2.0,
        "total_tokens": 100,
    }
    base.update(overrides)
    return ItemResult(**base)  # type: ignore[arg-type]


def test_summarise_computes_headline_metrics() -> None:
    results = [
        _result(id="hit"),
        _result(id="miss", source_paths=["api/z.py"], answer="Unsure [1].", fallback=True),
        _result(
            id="refuse",
            answerable=False,
            answer="I don't know from the indexed code.",
            refused=True,
            source_paths=[],
            source_numbers=[],
            expected_paths=[],
            expected_keywords=[],
            model=None,
        ),
        _result(
            id="halluc",
            answerable=False,
            answer="It uses Redux [1].",
            expected_paths=[],
            expected_keywords=[],
        ),
    ]
    s = m.summarise(results)
    assert s["hit@5"] == 0.5
    assert s["mrr"] == 0.5
    assert s["refusal_accuracy"] == 0.75
    assert s["unanswerable_answered"] == 1
    assert s["citation_validity"] == 1.0
    assert s["fallback_rate"] == pytest.approx(1 / 3)
    assert s["avg_tokens"] == 100


def test_summarise_counts_errors_and_excludes_them_from_rates() -> None:
    results = [_result(id="ok"), _result(id="boom", error="http 500", answer="")]
    s = m.summarise(results)
    assert s["errors"] == 1
    assert s["refusal_accuracy"] == 1.0
    assert s["hit@5"] == 1.0


def test_summarise_empty_returns_none_metrics() -> None:
    s = m.summarise([])
    assert s["mrr"] is None
    assert s["refusal_accuracy"] is None


def test_compare_reports_each_direction_and_conclusion() -> None:
    before = {"hit@5": 0.6, "mrr": 0.5, "avg_latency_s": 4.0, "refusal_accuracy": 0.8}
    after = {"hit@5": 0.8, "mrr": 0.5, "avg_latency_s": 6.0, "refusal_accuracy": 0.8}
    verdicts, conclusion = m.compare(before, after)
    assert verdicts["hit@5"] == "better"
    assert verdicts["mrr"] == "same"
    assert verdicts["avg_latency_s"] == "worse"
    assert verdicts["citation_rate"] == "n/a"
    assert "1 metrics better (hit@5)" in conclusion
    assert "1 worse (avg_latency_s)" in conclusion
