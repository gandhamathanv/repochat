from collections.abc import Awaitable, Callable

import pytest

from app.core.config import ModelSpec, Settings
from app.core.errors import (
    LLMBadRequestError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from app.llm.balancers.priority import priority
from app.llm.interfaces import LLMEvent, LLMUsage, ServedBy, TextDelta
from app.llm.router import ModelRouter
from app.llm.state_stores.memory import MemoryModelStateStore
from app.schemas.chat import Attempt, ChatMessage
from tests.unit.llm.conftest import FakeClock, FakeProvider, ok, providers_by_model

MESSAGES = [ChatMessage(role="user", content="q")]


class Harness:
    def __init__(
        self,
        *providers: FakeProvider,
        specs: list[ModelSpec] | None = None,
        backoff_base_seconds: float = 0.5,
    ) -> None:
        self.clock = FakeClock()
        self.store = MemoryModelStateStore()
        self.sleeps: list[float] = []
        self.providers = providers
        pool = specs or [ModelSpec(model=p.model) for p in providers]
        settings = Settings(
            _env_file=None,  # type: ignore[call-arg]
            llm_cooldown_seconds=60,
            llm_transient_retries=1,
            llm_backoff_base_seconds=backoff_base_seconds,
        )

        async def sleep(seconds: float) -> None:
            self.sleeps.append(seconds)

        sleeper: Callable[[float], Awaitable[None]] = sleep
        self.router = ModelRouter(
            pool,
            settings=settings,
            store=self.store,
            balancer=priority,
            provider_for=providers_by_model(*providers),
            clock=self.clock,
            sleep=sleeper,
        )

    async def run(self) -> list[LLMEvent]:
        return [e async for e in self.router.stream("sys", MESSAGES, step="answer")]


def served_by(events: list[LLMEvent]) -> ServedBy:
    first = events[0]
    assert isinstance(first, ServedBy)
    return first


async def test_first_model_serves_with_served_by_before_deltas() -> None:
    harness = Harness(FakeProvider("m1", ok("a")), FakeProvider("m2", ok()))
    events = await harness.run()
    assert [type(e) for e in events] == [ServedBy, TextDelta, LLMUsage]
    assert served_by(events) == ServedBy("m1", [Attempt(model="m1", outcome="ok")])


async def test_rate_limit_falls_back_and_model_is_skipped_until_cooldown_passes() -> None:
    m1 = FakeProvider("m1", [LLMRateLimitError()], ok())
    m2 = FakeProvider("m2", ok())
    harness = Harness(m1, m2)

    first = await harness.run()
    assert served_by(first).model == "m2"
    assert served_by(first).attempts == [
        Attempt(model="m1", outcome="rate_limited"),
        Attempt(model="m2", outcome="ok"),
    ]

    harness.clock.now += 59
    during = await harness.run()
    assert served_by(during).model == "m2"
    assert m1.calls == 1
    assert served_by(during).attempts[0] == Attempt(model="m1", outcome="cooling")

    harness.clock.now += 2
    assert served_by(await harness.run()).model == "m1"


async def test_retry_after_longer_than_cooldown_is_respected() -> None:
    m1 = FakeProvider("m1", [LLMRateLimitError(retry_after=120)], ok())
    harness = Harness(m1, FakeProvider("m2", ok()))
    await harness.run()

    harness.clock.now += 100
    assert served_by(await harness.run()).model == "m2"
    harness.clock.now += 21
    assert served_by(await harness.run()).model == "m1"


async def test_daily_quota_cools_down_past_the_minute_window() -> None:
    m1 = FakeProvider("m1", [LLMRateLimitError(daily=True)], ok())
    harness = Harness(m1, FakeProvider("m2", ok()))
    await harness.run()
    harness.clock.now += 3600
    assert served_by(await harness.run()).model == "m2"


async def test_budget_exhaustion_spills_over_without_calling_the_model() -> None:
    m1, m2 = FakeProvider("m1", ok()), FakeProvider("m2", ok())
    harness = Harness(m1, m2, specs=[ModelSpec(model="m1", rpm=1), ModelSpec(model="m2")])
    assert served_by(await harness.run()).model == "m1"
    second = await harness.run()
    assert served_by(second).model == "m2"
    assert Attempt(model="m1", outcome="over_budget") in served_by(second).attempts
    assert m1.calls == 1


async def test_token_usage_is_recorded_against_the_serving_model() -> None:
    harness = Harness(FakeProvider("m1", ok(tokens=(100, 50))))
    await harness.run()
    status = (await harness.store.snapshot([ModelSpec(model="m1")], harness.clock()))[0]
    assert status.tokens_this_minute == 150


async def test_all_models_cooling_raises_with_earliest_retry_after() -> None:
    m1 = FakeProvider("m1", [LLMRateLimitError()])
    m2 = FakeProvider("m2", [LLMRateLimitError(retry_after=90)])
    harness = Harness(m1, m2)
    with pytest.raises(LLMRateLimitError) as err:
        await harness.run()
    assert err.value.retry_after == 60
    assert "try again in 60 s" in err.value.message

    harness.clock.now += 20
    with pytest.raises(LLMRateLimitError) as again:
        await harness.run()
    assert again.value.retry_after == 40


async def test_transient_error_retries_same_model_with_backoff_then_succeeds() -> None:
    m1 = FakeProvider("m1", [LLMTimeoutError()], ok())
    harness = Harness(m1, FakeProvider("m2", ok()))
    events = await harness.run()
    assert served_by(events).model == "m1"
    assert m1.calls == 2
    assert harness.sleeps == [0.5]


async def test_backoff_base_comes_from_settings() -> None:
    m1 = FakeProvider("m1", [LLMTimeoutError()], ok())
    harness = Harness(m1, backoff_base_seconds=3.0)
    await harness.run()
    assert harness.sleeps == [3.0]


async def test_transient_errors_exhausted_move_to_next_model_without_cooldown() -> None:
    m1 = FakeProvider("m1", [LLMUnavailableError()], [LLMUnavailableError()], ok())
    harness = Harness(m1, FakeProvider("m2", ok()))
    first = await harness.run()
    assert served_by(first).model == "m2"
    assert Attempt(model="m1", outcome="error") in served_by(first).attempts
    assert served_by(await harness.run()).model == "m1"


async def test_all_models_failing_transiently_raises_the_last_error() -> None:
    harness = Harness(
        FakeProvider("m1", [LLMUnavailableError()]), FakeProvider("m2", [LLMTimeoutError()])
    )
    with pytest.raises(LLMTimeoutError):
        await harness.run()


async def test_bad_request_is_not_retried_or_failed_over() -> None:
    m2 = FakeProvider("m2", ok())
    harness = Harness(FakeProvider("m1", [LLMBadRequestError()]), m2)
    with pytest.raises(LLMBadRequestError):
        await harness.run()
    assert m2.calls == 0


async def test_error_after_first_token_is_raised_without_fallback() -> None:
    m1 = FakeProvider("m1", [TextDelta("partial"), LLMUnavailableError()])
    m2 = FakeProvider("m2", ok())
    harness = Harness(m1, m2)
    seen: list[LLMEvent] = []
    with pytest.raises(LLMUnavailableError):
        async for event in harness.router.stream("sys", MESSAGES, step="answer"):
            seen.append(event)
    assert [type(e) for e in seen] == [ServedBy, TextDelta]
    assert m2.calls == 0


async def test_partial_stream_records_estimated_tokens_on_failure() -> None:
    harness = Harness(FakeProvider("m1", [TextDelta("x" * 40), LLMUnavailableError()]))
    with pytest.raises(LLMUnavailableError):
        await harness.run()
    status = (await harness.store.snapshot([ModelSpec(model="m1")], harness.clock()))[0]
    assert status.tokens_this_minute == 10  # 40 chars / 4


async def test_partial_stream_records_estimated_tokens_when_consumer_stops_early() -> None:
    harness = Harness(FakeProvider("m1", [TextDelta("x" * 8), TextDelta("y" * 8), LLMUsage(1, 1)]))
    stream = harness.router.stream("sys", MESSAGES, step="answer")
    async for event in stream:
        if isinstance(event, TextDelta):
            break
    await stream.aclose()  # type: ignore[attr-defined]
    status = (await harness.store.snapshot([ModelSpec(model="m1")], harness.clock()))[0]
    assert status.tokens_this_minute == 2


async def test_reported_usage_is_not_double_counted_with_the_estimate() -> None:
    harness = Harness(FakeProvider("m1", ok("x" * 400, tokens=(7, 3))))
    await harness.run()
    status = (await harness.store.snapshot([ModelSpec(model="m1")], harness.clock()))[0]
    assert status.tokens_this_minute == 10
