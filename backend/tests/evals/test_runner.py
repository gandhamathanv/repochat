"""Offline tests for the runner's pure parts: SSE parsing, event folding, golden-set integrity."""

from tests.evals import run_evals as r
from tests.evals.metrics import REFUSAL_PHRASE

FRAMES = (
    'event: sources\ndata: {"sources":[{"n":1,"path":"api/a.py"}]}\n\n'
    'event: token\ndata: {"text":"Hello "}\n\n'
    'event: token\ndata: {"text":"[1]"}\n\n'
    'event: done\ndata: {"usage":{"steps":[],"total":{"total":7}},"timings_ms":{"total":5},'
    '"refused":false}\n\n'
)


def test_parse_sse_yields_each_frame_in_order() -> None:
    events = list(r.parse_sse(FRAMES.split("\n")))
    assert [e for e, _ in events] == ["sources", "token", "token", "done"]


def test_fold_events_collects_answer_sources_and_usage() -> None:
    outcome = r.fold_events(r.parse_sse(FRAMES.split("\n")))
    assert outcome.answer == "Hello [1]"
    assert outcome.sources[0]["path"] == "api/a.py"
    assert outcome.usage == {"steps": [], "total": {"total": 7}}
    assert not outcome.refused


def test_fold_events_keeps_error_event() -> None:
    frames = 'event: error\ndata: {"code":"llm_rate_limited","retry_after":3.0}\n\n'
    outcome = r.fold_events(r.parse_sse(frames.split("\n")))
    assert outcome.error == {"code": "llm_rate_limited", "retry_after": 3.0}


def test_to_item_result_flags_fallback_model() -> None:
    usage = {
        "steps": [
            {
                "step": "answer",
                "model": "flash-lite",
                "attempts": [{"model": "flash", "outcome": "rate_limited"}, {"outcome": "ok"}],
            }
        ],
        "total": {"total": 9},
    }
    item = {"id": "x", "category": "how", "answerable": True}
    result = r.to_item_result(item, r.ChatOutcome(answer="a [1]", usage=usage), 1.5)
    assert result.fallback
    assert result.model == "flash-lite"
    assert result.total_tokens == 9


def test_golden_set_is_well_formed() -> None:
    golden = r.load_golden(r.GOLDEN_PATH)
    items = golden["items"]
    ids = [i["id"] for i in items]
    assert len(ids) == len(set(ids))
    assert 20 <= len(items) <= 40
    assert len(golden["repo"]["commit_sha"]) == 40
    for item in items:
        assert item["answerable"] == (item["category"] != "unanswerable")
        assert bool(item["expected_paths"]) == item["answerable"]
        assert ("history" in item) == (item["category"] == "follow_up")


def test_refusal_phrase_matches_contract_text() -> None:
    assert REFUSAL_PHRASE == "i don't know from the indexed code"
