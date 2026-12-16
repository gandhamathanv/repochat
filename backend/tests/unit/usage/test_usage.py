from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.llm.interfaces import LLMUsage, ServedBy, TextDelta
from app.schemas.chat import Attempt, UsageStep
from app.usage.context import record_usage, use_tracker
from app.usage.steps import UsageStepBuilder
from app.usage.stores.memory import MemoryUsageStore
from app.usage.tracker import RecordingTracker


def _step(step: str, model: str, inp: int, out: int) -> UsageStep:
    return UsageStep(step=step, model=model, input_tokens=inp, output_tokens=out)


def test_tracker_sums_steps() -> None:
    tracker = RecordingTracker("r1")
    tracker.record(_step("rewrite", "lite", 10, 5))
    summary = tracker.record(_step("answer", "flash", 100, 50))
    assert summary.request_id == "r1"
    assert (summary.total.input, summary.total.output, summary.total.total) == (110, 55, 165)


def test_record_usage_without_tracker_returns_false() -> None:
    assert record_usage(_step("rewrite", "m", 1, 1)) is False


def test_record_usage_inside_use_tracker_records() -> None:
    tracker = RecordingTracker("r")
    with use_tracker(tracker):
        assert record_usage(_step("rewrite", "m", 1, 1)) is True
    assert len(tracker.steps) == 1
    assert record_usage(_step("rewrite", "m", 1, 1)) is False


def test_step_builder_collects_model_attempts_text_usage() -> None:
    builder = UsageStepBuilder(step="answer")
    attempts = [Attempt(model="a", outcome="rate_limited"), Attempt(model="b", outcome="ok")]
    assert builder.feed(ServedBy(model="b", attempts=attempts)) is None
    assert builder.feed(TextDelta("hi")) == "hi"
    builder.feed(LLMUsage(input_tokens=3, output_tokens=4, estimated=True))
    step = builder.build()
    assert (step.model, step.input_tokens, step.output_tokens, step.estimated) == ("b", 3, 4, True)
    assert step.attempts == attempts
    assert builder.text == "hi"
    assert step.latency_ms is not None


def test_step_builder_without_usage_marks_estimated() -> None:
    assert UsageStepBuilder(step="answer").build().estimated is True


def test_step_builder_without_usage_estimates_tokens_from_text() -> None:
    builder = UsageStepBuilder(step="answer", input_tokens_estimate=30)
    builder.feed(TextDelta("x" * 9))
    step = builder.build()
    assert (step.input_tokens, step.output_tokens, step.estimated) == (30, 3, True)


async def test_memory_store_since_filter_accepts_naive_datetime_as_utc() -> None:
    store = MemoryUsageStore()
    tracker = store.new_tracker("r1", None)
    tracker.record(_step("answer", "m", 1, 1))
    await tracker.flush()
    past = (datetime.now(UTC) - timedelta(hours=1)).replace(tzinfo=None)
    future = (datetime.now(UTC) + timedelta(hours=1)).replace(tzinfo=None)
    assert (await store.report(None, past)).requests == 1
    assert (await store.report(None, future)).requests == 0


async def test_memory_store_flush_and_report() -> None:
    store = MemoryUsageStore()
    repo = uuid4()
    t1 = store.new_tracker("r1", repo)
    t1.record(_step("rewrite", "lite", 10, 5))
    t1.record(_step("answer", "flash", 100, 50))
    await t1.flush()
    await t1.flush()  # idempotent
    t2 = store.new_tracker("r2", uuid4())
    t2.record(_step("answer", "flash", 1, 1))
    await t2.flush()
    report = await store.report(repo, None)
    assert report.requests == 1
    assert (report.input_tokens, report.output_tokens, report.total_tokens) == (110, 55, 165)
    assert report.by_step == {"rewrite": 15, "answer": 150}
    assert report.by_model == {"lite": 15, "flash": 150}
    assert (await store.report(None, None)).requests == 2
    future = datetime.now(UTC) + timedelta(hours=1)
    assert (await store.report(None, future)).requests == 0
