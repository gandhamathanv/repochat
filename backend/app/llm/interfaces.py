"""LLM contracts.

- ``LLMProvider``: one adapter per (provider, model), e.g. Gemini ``gemini-3.6-flash``.
- ``Balancer``: picks the next model from a pool snapshot (pure function).
- ``ModelStateStore``: cooldowns + per-minute/day request/token counters.
- ``LLMClient``: what the rest of the app uses. The router implements it over a pool, so callers
  never know there are several models.
"""

from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from app.core.config import ModelSpec
from app.core.registry import Registry
from app.schemas.chat import Attempt, ChatMessage


@dataclass(frozen=True)
class TextDelta:
    text: str


@dataclass(frozen=True)
class LLMUsage:
    input_tokens: int
    output_tokens: int
    estimated: bool = False


@dataclass(frozen=True)
class ServedBy:
    """Emitted once by the router before the first TextDelta: which model is answering and
    which attempts were made/skipped on the way."""

    model: str
    attempts: list[Attempt] = field(default_factory=list)


LLMEvent = TextDelta | LLMUsage | ServedBy


class LLMProvider(Protocol):
    @property
    def model(self) -> str: ...

    def stream(
        self, system: str, messages: Sequence[ChatMessage], *, max_output_tokens: int
    ) -> AsyncIterator[TextDelta | LLMUsage]:
        """Yield TextDelta*, then exactly one LLMUsage. Raise app.core.errors.LLMError subclasses
        (LLMRateLimitError with retry_after/daily for 429s). No internal 429 retries."""
        ...


class LLMClient(Protocol):
    def stream(
        self, system: str, messages: Sequence[ChatMessage], *, step: str
    ) -> AsyncIterator[LLMEvent]:
        """Yield ServedBy, TextDelta*, LLMUsage. ``step`` labels usage ("rewrite", "answer")."""
        ...


@dataclass(frozen=True)
class ModelStatus:
    spec: ModelSpec
    available: bool
    cooling_until: float | None  # epoch seconds
    requests_this_minute: int
    tokens_this_minute: int
    requests_today: int

    @property
    def remaining_minute_requests(self) -> float:
        if self.spec.rpm is None:
            return float("inf")
        return max(self.spec.rpm - self.requests_this_minute, 0)


class ModelStateStore(Protocol):
    async def snapshot(self, specs: Sequence[ModelSpec], now: float) -> list[ModelStatus]: ...

    async def record_request(self, model: str, now: float) -> None: ...

    async def record_tokens(self, model: str, tokens: int, now: float) -> None: ...

    async def cool_down(self, model: str, until: float) -> None: ...


# Pick the next model to try (only from ``available`` entries), or None if none is usable.
Balancer = Callable[[Sequence[ModelStatus]], ModelStatus | None]

# Build a provider adapter for one pool entry.
ProviderFactory = Callable[[ModelSpec], LLMProvider]

providers: Registry[ProviderFactory] = Registry("llm provider", "app.llm.providers")
balancers: Registry[Balancer] = Registry("balancer", "app.llm.balancers")
state_stores: Registry[ModelStateStore] = Registry("model state store", "app.llm.state_stores")
