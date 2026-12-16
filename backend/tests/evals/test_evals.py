"""Opt-in end-to-end eval: needs a running backend with a real LLM key.

    EVAL_BASE_URL=http://localhost:8000 uv run pytest -m eval tests/evals/test_evals.py

Thresholds are deliberately modest floors for a free-tier setup, not targets; tighten them
once a baseline is recorded. Each is documented next to its constant.
"""

import os

import pytest

from tests.evals.run_evals import EvalConfig, run_evals, write_report

pytestmark = pytest.mark.eval

HIT_AT_5_MIN = 0.7  # an expected file appears in the top-5 sources for >= 70% of answerable items
REFUSAL_ACCURACY_MIN = 0.75  # unanswerable refused AND answerable not refused, >= 75% of items
CITATION_VALIDITY_MIN = 0.9  # >= 90% of answers that cite only cite sources that were sent
CITATION_RATE_MIN = 0.8  # >= 80% of answered answerable items carry at least one [n]


def test_golden_set_meets_minimum_thresholds() -> None:
    base_url = os.environ.get("EVAL_BASE_URL")
    if not base_url:
        pytest.skip("EVAL_BASE_URL not set")
    report = run_evals(EvalConfig(base_url=base_url, label="pytest"))
    write_report(report, None)
    summary = report["summary"]
    assert summary["errors"] == 0, "some questions errored; see the results file"
    assert summary["hit@5"] >= HIT_AT_5_MIN
    assert summary["refusal_accuracy"] >= REFUSAL_ACCURACY_MIN
    assert summary["citation_validity"] >= CITATION_VALIDITY_MIN
    assert summary["citation_rate"] >= CITATION_RATE_MIN
