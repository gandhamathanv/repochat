"""Multi-model LLM client: pool + balancer + state store behind the ``LLMClient`` interface.

Fallback only happens before the first event of a stream; after that, errors propagate."""

import asyncio
import logging
import time
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable, Sequence
from contextlib import aclosing
from typing import TYPE_CHECKING

import anyio

from app.core.config import ModelSpec, Settings
from app.core.errors import (
    LLMError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from app.llm.interfaces import (
    Balancer,
    LLMEvent,
    LLMProvider,
    LLMUsage,
    ModelStateStore,
    ModelStatus,
    ProviderFactory,
    ServedBy,
    TextDelta,
    providers,
)
from app.llm.quota_time import next_pacific_midnight
from app.schemas.chat import Attempt, ChatMessage
from app.usage.steps import CHARS_PER_TOKEN

if TYPE_CHECKING:
    from app.container import Container

logger = logging.getLogger(__name__)


class ModelRouter:
    def __init__(
        self,
        pool: Sequence[ModelSpec],
        *,
        settings: Settings,
        store: ModelStateStore,
        balancer: Balancer,
        provider_for: Callable[[ModelSpec], LLMProvider],
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._pool = list(pool)
        self._settings = settings
        self._store = store
        self._balancer = balancer
        self._provider_for = provider_for
        self._clock = clock
        self._sleep = sleep

    @classmethod
    def from_container(cls, container: "Container", pool: list[ModelSpec]) -> "ModelRouter":
        factories: dict[str, ProviderFactory] = {}
        instances: dict[tuple[str, str], LLMProvider] = {}

        def provider_for(spec: ModelSpec) -> LLMProvider:
            key = (spec.provider, spec.model)
            if key not in instances:
                if spec.provider not in factories:
                    factories[spec.provider] = providers.build(spec.provider, container)
                instances[key] = factories[spec.provider](spec)
            return instances[key]

        return cls(
            pool,
            settings=container.settings,
            store=container.model_state_store,
            balancer=container.balancer,
            provider_for=provider_for,
        )

    async def stream(
        self, system: str, messages: Sequence[ChatMessage], *, step: str
    ) -> AsyncIterator[LLMEvent]:
        attempts: list[Attempt] = []
        failed: set[str] = set()
        noted: set[str] = set()
        last_error: LLMError | None = None
        while True:
            now = self._clock()
            snapshot = await self._store.snapshot(self._pool, now)
            self._note_skipped(snapshot, failed, noted, attempts)
            candidates = [s for s in snapshot if s.available and s.spec.model not in failed]
            chosen = self._balancer(candidates)
            if chosen is None:
                raise self._exhausted(snapshot, now, last_error)
            spec = chosen.spec
            outcome = await self._try_model(spec, system, messages, step, attempts)
            if isinstance(outcome, LLMError):
                last_error = outcome
                failed.add(spec.model)
                continue
            async with aclosing(outcome):  # closing us early must close the relay too
                async for event in outcome:
                    yield event
            return

    async def _try_model(
        self,
        spec: ModelSpec,
        system: str,
        messages: Sequence[ChatMessage],
        step: str,
        attempts: list[Attempt],
    ) -> AsyncGenerator[LLMEvent] | LLMError:
        """Open the stream on ``spec`` and read its first event. Returns the remaining stream
        (first event included) on success, or the error that justifies falling back."""
        provider = self._provider_for(spec)
        retries_left = self._settings.llm_transient_retries
        attempt_no = 0
        while True:
            await self._store.record_request(spec.model, self._clock())
            stream = provider.stream(
                system, messages, max_output_tokens=self._settings.llm_max_output_tokens
            )
            try:
                first = await anext(stream)
            except StopAsyncIteration:
                return LLMUnavailableError("The language model returned no output.")
            except LLMRateLimitError as exc:
                await self._cool_down(spec, exc)
                attempts.append(Attempt(model=spec.model, outcome="rate_limited"))
                logger.warning("model rate limited", extra={"model": spec.model, "step": step})
                return exc
            except (LLMTimeoutError, LLMUnavailableError) as exc:
                if retries_left > 0:
                    retries_left -= 1
                    await self._sleep(self._settings.llm_backoff_base_seconds * 2**attempt_no)
                    attempt_no += 1
                    continue
                attempts.append(Attempt(model=spec.model, outcome="error"))
                logger.warning(
                    "model failed, falling back", extra={"model": spec.model, "step": step}
                )
                return exc
            attempts.append(Attempt(model=spec.model, outcome="ok"))
            return self._relay(spec, first, stream, list(attempts))

    async def _relay(
        self,
        spec: ModelSpec,
        first: TextDelta | LLMUsage,
        rest: AsyncIterator[TextDelta | LLMUsage],
        attempts: list[Attempt],
    ) -> AsyncGenerator[LLMEvent]:
        yield ServedBy(model=spec.model, attempts=attempts)
        event: TextDelta | LLMUsage = first
        reported = False
        streamed_chars = 0
        try:
            while True:
                if isinstance(event, LLMUsage):
                    reported = True
                    await self._store.record_tokens(
                        spec.model, event.input_tokens + event.output_tokens, self._clock()
                    )
                else:
                    streamed_chars += len(event.text)
                yield event
                try:
                    event = await anext(rest)
                except StopAsyncIteration:
                    return
        finally:
            if not reported and streamed_chars:
                await self._record_partial_tokens(spec.model, streamed_chars)

    async def _record_partial_tokens(self, model: str, chars: int) -> None:
        """A stream that ended without its usage report (abort / failure) still spent tokens:
        count an estimate so the per-minute budget stays honest. Shielded against cancellation."""
        with anyio.CancelScope(shield=True):
            try:
                await self._store.record_tokens(
                    model, (chars + CHARS_PER_TOKEN - 1) // CHARS_PER_TOKEN, self._clock()
                )
            except Exception:
                logger.exception("recording partial token usage failed", extra={"model": model})

    async def _cool_down(self, spec: ModelSpec, exc: LLMRateLimitError) -> None:
        now = self._clock()
        if exc.daily:
            until = next_pacific_midnight(now)
        else:
            until = now + max(self._settings.llm_cooldown_seconds, exc.retry_after or 0.0)
        await self._store.cool_down(spec.model, until)

    @staticmethod
    def _note_skipped(
        snapshot: Sequence[ModelStatus],
        failed: set[str],
        noted: set[str],
        attempts: list[Attempt],
    ) -> None:
        for status in snapshot:
            model = status.spec.model
            if status.available or model in failed or model in noted:
                continue
            noted.add(model)
            outcome = "cooling" if status.cooling_until is not None else "over_budget"
            attempts.append(Attempt(model=model, outcome=outcome))

    def _exhausted(
        self, snapshot: Sequence[ModelStatus], now: float, last_error: LLMError | None
    ) -> LLMError:
        ends = [s.cooling_until for s in snapshot if s.cooling_until is not None]
        if ends:
            wait = max(min(ends) - now, 0.0)
        elif last_error is not None:
            return last_error
        else:
            wait = self._settings.llm_cooldown_seconds
        return LLMRateLimitError(
            f"All models are busy, try again in {round(wait)} s", retry_after=wait
        )
