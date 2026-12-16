import asyncio
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from app.core.errors import InvalidInputError, LLMRateLimitError
from app.generation.context import ContextLimits
from app.generation.interfaces import PromptSet
from app.generation.pipelines.langgraph import LangGraphPipeline, PipelineDeps, _flush
from app.generation.rewriters.llm import LLMRewriter
from app.guardrails.input_guards.injection_hint import check_injection
from app.guardrails.input_guards.length import check_length
from app.guardrails.interfaces import GuardResult
from app.guardrails.output_guards.citation_check import citation_check
from app.llm.interfaces import LLMEvent, ServedBy, TextDelta
from app.schemas.chat import (
    ChatEvent,
    ChatMessage,
    DoneEvent,
    ErrorEvent,
    Mention,
    SourcesEvent,
    TokenEvent,
    UsageEvent,
)
from app.schemas.repo import Repo
from app.usage.stores.memory import MemoryUsageStore
from tests.unit.generation.fakes import FakeLLM, FakeRetriever, make_chunk, scored

REPO_ID = uuid4()
PROMPTS = PromptSet(
    version="t",
    answer_system="ANSWER",
    answer_user_template="{sources}\n\nQuestion: {question}",
    rewrite_system="R",
    rewrite_user_template="{conversation}\n{question}",
    refusal_text="NOPE",
)
DIAGRAM = Path(__file__).resolve().parents[4] / "docs" / "diagrams" / "chat-graph.mmd"


async def _get_repo(repo_id: UUID) -> Repo:
    now = datetime.now(UTC)
    return Repo(
        id=repo_id,
        name="o/r",
        source="github",
        url="https://github.com/o/r",
        commit_sha="sha1",
        status="ready",
        progress=1,
        created_at=now,
        updated_at=now,
    )


def _length(q: str) -> GuardResult:
    return check_length(q, max_chars=100)


def _pipeline(
    retriever: FakeRetriever,
    answer: FakeLLM,
    rewrite: FakeLLM | None = None,
    store: MemoryUsageStore | None = None,
) -> LangGraphPipeline:
    return LangGraphPipeline(
        PipelineDeps(
            retriever=retriever,
            rewriter=LLMRewriter(
                rewrite or FakeLLM(["standalone query"], model="lite"),
                PROMPTS,
                history_turns=3,
                max_query_chars=200,
            ),
            answer_llm=answer,
            prompt_set=PROMPTS,
            input_guards=[_length, check_injection],
            output_guards=[citation_check],
            usage_store=store or MemoryUsageStore(),
            get_repo=_get_repo,
            top_k=4,
            limits=ContextLimits(history_turns=3, token_budget=4000, max_snippet_chars=4000),
        )
    )


def _retriever() -> FakeRetriever:
    return FakeRetriever([scored(make_chunk(REPO_ID, path="app/main.py", start=3, end=9))])


async def _collect(
    pipeline: LangGraphPipeline, messages: list[ChatMessage], mentions: Sequence[Mention] = ()
) -> list[ChatEvent]:
    return [e async for e in pipeline.run(REPO_ID, messages, "req-1", mentions)]


def _types(events: list[ChatEvent]) -> list[str]:
    return [e.type for e in events]


Q1 = [ChatMessage(role="user", content="How does main work?")]
FOLLOW_UP = [
    *Q1,
    ChatMessage(role="assistant", content="It returns 1 [1]."),
    ChatMessage(role="user", content="and who calls it?"),
]


async def test_pipeline_answer_event_order_first_turn() -> None:
    answer = FakeLLM(["main ", "returns 1 [1]"])
    events = await _collect(_pipeline(_retriever(), answer), Q1)
    assert _types(events) == ["sources", "token", "token", "usage", "done"]
    sources = events[0]
    assert isinstance(sources, SourcesEvent)
    assert sources.sources[0].url == "https://github.com/o/r/blob/sha1/app/main.py#L3-L9"
    done = events[-1]
    assert isinstance(done, DoneEvent)
    assert done.refused is False
    assert set(done.timings_ms) == {"rewrite", "retrieve", "generate", "total"}
    assert answer.calls[0][0] == "ANSWER"
    assert answer.calls[0][2] == "answer"


async def test_pipeline_follow_up_rewrite_usage_after_sources_and_totals() -> None:
    retriever = _retriever()
    store = MemoryUsageStore()
    answer = FakeLLM(["ok [1]"], model="flash")
    events = await _collect(_pipeline(retriever, answer, store=store), FOLLOW_UP)
    assert _types(events) == ["sources", "usage", "token", "usage", "done"]
    assert retriever.calls[0][0] == "standalone query"
    # the answer prompt keeps the user's own words
    assert answer.calls[0][1][-1].content.endswith("Question: and who calls it?")
    done = events[-1]
    assert isinstance(done, DoneEvent) and done.usage is not None
    assert [(s.step, s.model) for s in done.usage.steps] == [
        ("rewrite", "lite"),
        ("answer", "flash"),
    ]
    assert (done.usage.total.input, done.usage.total.output, done.usage.total.total) == (
        200,
        40,
        240,
    )
    assert len(store.records) == 2


async def test_pipeline_refusal_skips_llm_and_matches_contract() -> None:
    answer = FakeLLM()
    events = await _collect(_pipeline(FakeRetriever([]), answer), Q1)
    assert _types(events) == ["sources", "token", "done"]
    assert isinstance(events[0], SourcesEvent) and events[0].sources == []
    assert isinstance(events[1], TokenEvent) and events[1].text == "NOPE"
    done = events[2]
    assert isinstance(done, DoneEvent)
    assert done.refused is True
    assert done.usage is not None and done.usage.steps == []
    assert answer.calls == []


async def test_pipeline_rate_limit_yields_error_event_with_retry_after() -> None:
    answer = FakeLLM(
        error=LLMRateLimitError("All models are busy, try again in 42 s", retry_after=42)
    )
    events = await _collect(_pipeline(_retriever(), answer), Q1)
    assert _types(events) == ["sources", "error"]
    error = events[-1]
    assert isinstance(error, ErrorEvent)
    assert (error.code, error.retry_after) == ("llm_rate_limited", 42)
    assert "42 s" in error.message


async def test_pipeline_mid_stream_failure_ends_with_error() -> None:
    answer = FakeLLM(["a", "b"], error=LLMRateLimitError(retry_after=1), error_after=1)
    events = await _collect(_pipeline(_retriever(), answer), Q1)
    assert _types(events) == ["sources", "token", "error"]


async def test_pipeline_input_rejection_raises_before_any_event() -> None:
    retriever = _retriever()
    with pytest.raises(InvalidInputError):
        await _collect(
            _pipeline(retriever, FakeLLM()), [ChatMessage(role="user", content="x" * 101)]
        )
    assert retriever.calls == []


async def test_pipeline_app_error_before_first_event_is_raised() -> None:
    class Busy(FakeRetriever):
        async def retrieve(self, *args: object, **kwargs: object) -> list:  # type: ignore[override]
            raise LLMRateLimitError("busy", retry_after=5)

    with pytest.raises(LLMRateLimitError):
        await _collect(_pipeline(Busy([]), FakeLLM()), Q1)


async def test_pipeline_unexpected_error_maps_to_internal_error() -> None:
    class Boom(FakeRetriever):
        async def retrieve(self, *args: object, **kwargs: object) -> list:  # type: ignore[override]
            raise RuntimeError("db down")

    events = await _collect(_pipeline(Boom([]), FakeLLM()), Q1)
    assert _types(events) == ["error"]
    assert isinstance(events[0], ErrorEvent) and events[0].code == "internal_error"
    assert "db down" not in events[0].message


async def test_pipeline_usage_event_always_precedes_done_on_answer() -> None:
    events = await _collect(_pipeline(_retriever(), FakeLLM(["x"])), Q1)
    usage = [e for e in events if isinstance(e, UsageEvent)]
    assert usage and usage[-1].usage.total.total == 120


async def test_pipeline_mid_stream_failure_still_records_estimated_answer_step() -> None:
    store = MemoryUsageStore()
    answer = FakeLLM(["x" * 40, "b"], error=LLMRateLimitError(retry_after=1), error_after=1)
    await _collect(_pipeline(_retriever(), answer, store=store), FOLLOW_UP)
    steps = {r.step.step: r.step for r in store.records}
    assert steps["rewrite"] is not None
    assert steps["answer"].estimated is True
    assert steps["answer"].output_tokens == 10
    assert steps["answer"].input_tokens > 0


class StallingLLM(FakeLLM):
    """Streams one delta, then hangs (a slow model) until cancelled."""

    async def stream(  # type: ignore[override]
        self, system: str, messages: Sequence[ChatMessage], *, step: str
    ) -> AsyncIterator[LLMEvent]:
        if step != "answer":
            async for event in super().stream(system, messages, step=step):
                yield event
            return
        yield ServedBy(model="stall", attempts=[])
        yield TextDelta("x" * 40)
        await asyncio.sleep(60)


async def test_pipeline_client_abort_flushes_rewrite_and_estimated_answer_step() -> None:
    store = MemoryUsageStore()
    pipeline = _pipeline(_retriever(), StallingLLM(), store=store)
    seen_token = asyncio.Event()

    async def consume() -> None:
        async for event in pipeline.run(REPO_ID, FOLLOW_UP, "req-1"):
            if isinstance(event, TokenEvent):
                seen_token.set()

    task = asyncio.create_task(consume())
    await asyncio.wait_for(seen_token.wait(), 5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    steps = {r.step.step: r.step for r in store.records}
    assert set(steps) == {"rewrite", "answer"}
    assert steps["answer"].estimated is True
    assert steps["answer"].output_tokens == 10


async def test_pipeline_closed_by_consumer_flushes_answer_step() -> None:
    store = MemoryUsageStore()
    pipeline = _pipeline(_retriever(), FakeLLM(["x" * 40, "y" * 40], usage=None), store=store)
    events = pipeline.run(REPO_ID, FOLLOW_UP, "req-2")
    async for event in events:
        if isinstance(event, TokenEvent):
            break
    await events.aclose()
    steps = {r.step.step: r.step for r in store.records}
    assert set(steps) == {"rewrite", "answer"}
    assert steps["answer"].estimated is True


async def test_flush_is_shielded_from_cancellation() -> None:
    flushed: list[str] = []

    class SlowTracker:
        async def flush(self) -> None:
            await asyncio.sleep(0.01)
            flushed.append("done")

    async def run() -> None:
        try:
            await asyncio.sleep(10)
        finally:
            await _flush(SlowTracker())  # type: ignore[arg-type]

    task = asyncio.create_task(run())
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert flushed == ["done"]


def test_mermaid_diagram_is_current() -> None:
    mermaid = _pipeline(_retriever(), FakeLLM()).mermaid()
    for node in (
        "guard_input",
        "rewrite",
        "route_intent",
        "retrieve",
        "generate",
        "refuse",
        "finalize",
    ):
        assert node in mermaid
    if DIAGRAM.exists():  # docs/ is not mounted when tests run inside the backend container
        assert DIAGRAM.read_text() == mermaid


async def test_pipeline_passes_mentions_to_the_retriever() -> None:
    retriever = _retriever()
    mentions = [Mention(kind="folder", path="app")]
    events = await _collect(_pipeline(retriever, FakeLLM()), Q1, mentions)
    assert _types(events)[0] == "sources"
    assert retriever.mentions_seen == [mentions]


async def test_pipeline_without_mentions_passes_none() -> None:
    retriever = _retriever()
    await _collect(_pipeline(retriever, FakeLLM()), Q1)
    assert retriever.mentions_seen == [[]]
