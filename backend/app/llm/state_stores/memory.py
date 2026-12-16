"""In-process model state: cooldowns plus sliding-window request/token counters.
Per backend process; use a shared store (postgres/redis) when running several replicas."""

import asyncio
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.core.config import ModelSpec
from app.llm.interfaces import ModelStateStore, ModelStatus, state_stores
from app.llm.quota_time import pacific_day

WINDOW_SECONDS = 60.0


@dataclass
class _ModelState:
    cooling_until: float | None = None
    requests: deque[float] = field(default_factory=deque)
    tokens: deque[tuple[float, int]] = field(default_factory=deque)
    day: str = ""
    requests_today: int = 0


class MemoryModelStateStore:
    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._states: dict[str, _ModelState] = {}

    def _state(self, model: str) -> _ModelState:
        return self._states.setdefault(model, _ModelState())

    @staticmethod
    def _prune(state: _ModelState, now: float) -> None:
        horizon = now - WINDOW_SECONDS
        while state.requests and state.requests[0] <= horizon:
            state.requests.popleft()
        while state.tokens and state.tokens[0][0] <= horizon:
            state.tokens.popleft()
        today = pacific_day(now)
        if state.day != today:
            state.day = today
            state.requests_today = 0

    async def snapshot(self, specs: Sequence[ModelSpec], now: float) -> list[ModelStatus]:
        async with self._lock:
            statuses = []
            for spec in specs:
                state = self._state(spec.model)
                self._prune(state, now)
                cooling = state.cooling_until is not None and state.cooling_until > now
                requests = len(state.requests)
                tokens = sum(count for _, count in state.tokens)
                within_budget = (
                    (spec.rpm is None or requests < spec.rpm)
                    and (spec.tpm is None or tokens < spec.tpm)
                    and (spec.rpd is None or state.requests_today < spec.rpd)
                )
                statuses.append(
                    ModelStatus(
                        spec=spec,
                        available=not cooling and within_budget,
                        cooling_until=state.cooling_until if cooling else None,
                        requests_this_minute=requests,
                        tokens_this_minute=tokens,
                        requests_today=state.requests_today,
                    )
                )
            return statuses

    async def record_request(self, model: str, now: float) -> None:
        async with self._lock:
            state = self._state(model)
            self._prune(state, now)
            state.requests.append(now)
            state.requests_today += 1

    async def record_tokens(self, model: str, tokens: int, now: float) -> None:
        async with self._lock:
            state = self._state(model)
            self._prune(state, now)
            state.tokens.append((now, tokens))

    async def cool_down(self, model: str, until: float) -> None:
        async with self._lock:
            state = self._state(model)
            state.cooling_until = max(state.cooling_until or 0.0, until)


@state_stores.register("memory")
def build_memory_store(_container: object) -> ModelStateStore:
    return MemoryModelStateStore()
