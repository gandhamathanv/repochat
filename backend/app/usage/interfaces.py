from datetime import datetime
from typing import Protocol
from uuid import UUID

from pydantic import BaseModel

from app.core.registry import Registry
from app.schemas.chat import UsageStep, UsageSummary


class UsageTracker(Protocol):
    """One per chat request. Accumulates steps; ``summary`` is what the SSE ``usage``
    event sends."""

    def record(self, step: UsageStep) -> UsageSummary: ...

    def summary(self) -> UsageSummary: ...

    async def flush(self) -> None:
        """Persist recorded steps (called once when the request ends)."""
        ...


class UsageReport(BaseModel):
    requests: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    by_step: dict[str, int]
    by_model: dict[str, int]


class UsageStore(Protocol):
    def new_tracker(self, request_id: str, repo_id: UUID | None) -> UsageTracker: ...

    async def report(self, repo_id: UUID | None, since: datetime | None) -> UsageReport: ...


usage_stores: Registry[UsageStore] = Registry("usage store", "app.usage.stores")
