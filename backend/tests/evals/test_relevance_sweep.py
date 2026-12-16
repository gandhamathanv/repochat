import json
from pathlib import Path

import pytest

from tests.evals.relevance_sweep import (
    ItemScore,
    candidate_thresholds,
    format_table,
    load_questions,
    summarize,
    sweep,
)

SCORES = [
    ItemScore("a1", True, 0.60),
    ItemScore("a2", True, 0.50),
    ItemScore("u1", False, 0.40),
    ItemScore("u2", False, 0.30),
]


def test_sweep_counts_kept_and_refused_per_threshold() -> None:
    rows = {r.threshold: r for r in sweep(SCORES, [0.35, 0.45, 0.55])}
    assert (rows[0.35].answerable_kept, rows[0.35].unanswerable_refused) == (1.0, 0.5)
    assert (rows[0.45].answerable_kept, rows[0.45].unanswerable_refused) == (1.0, 1.0)
    assert (rows[0.55].answerable_kept, rows[0.55].unanswerable_refused) == (0.5, 1.0)


def test_summarize_recommends_min_answerable_minus_margin() -> None:
    summary = summarize(SCORES, margin=0.02)
    assert summary.recommended == pytest.approx(0.48)
    assert summary.gap == pytest.approx(0.10)
    assert not summary.overlap


def test_summarize_flags_overlap() -> None:
    overlapping = [*SCORES, ItemScore("u3", False, 0.55)]
    summary = summarize(overlapping)
    assert summary.overlap
    assert summary.gap < 0


def test_summarize_requires_both_classes() -> None:
    with pytest.raises(ValueError):
        summarize([ItemScore("a", True, 0.5)])


def test_candidate_thresholds_cover_observed_range() -> None:
    thresholds = candidate_thresholds(SCORES)
    assert thresholds[0] <= 0.30
    assert thresholds[-1] >= 0.60


def test_format_table_sorts_descending_and_lists_summary() -> None:
    text = format_table(SCORES, summarize(SCORES))
    assert text.index("a1") < text.index("u2")
    assert "recommended" in text


def test_load_questions_uses_standalone_question_text(tmp_path: Path) -> None:
    golden = tmp_path / "g.json"
    golden.write_text(
        json.dumps({"items": [{"id": "x", "question": "q?", "answerable": False, "history": []}]})
    )
    assert load_questions(golden) == [{"id": "x", "answerable": False, "question": "q?"}]
