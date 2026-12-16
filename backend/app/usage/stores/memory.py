"""In-process usage store for tests and local dev (lost on restart)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from app.container import Container
from app.schemas.chat import UsageStep
from app.usage.interfaces import UsageReport, UsageStore, usage_stores
from app.usage.tracker import RecordingTracker


@dataclass(frozen=True)
class UsageRecord:
    request_id: str
    repo_id: UUID | None
    step: UsageStep
    created_at: datetime


def _as_utc(moment: datetime) -> datetime:
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment


def _matches(record: UsageRecord, repo_id: UUID | None, since: datetime | None) -> bool:
    return (repo_id is None or record.repo_id == repo_id) and (
        since is None or record.created_at >= _as_utc(since)
    )


class MemoryUsageTracker(RecordingTracker):
    def __init__(self, store: "MemoryUsageStore", request_id: str, repo_id: UUID | None) -> None:
        super().__init__(request_id)
        self._store = store
        self._repo_id = repo_id
        self._flushed = 0

    async def flush(self) -> None:
        now = datetime.now(UTC)
        for step in self.steps[self._flushed :]:
            self._store.records.append(UsageRecord(self.request_id, self._repo_id, step, now))
        self._flushed = len(self.steps)


class MemoryUsageStore:
    def __init__(self) -> None:
        self.records: list[UsageRecord] = []

    def new_tracker(self, request_id: str, repo_id: UUID | None) -> MemoryUsageTracker:
        return MemoryUsageTracker(self, request_id, repo_id)

    async def report(self, repo_id: UUID | None, since: datetime | None) -> UsageReport:
        rows = [r for r in self.records if _matches(r, repo_id, since)]
        by_step: dict[str, int] = {}
        by_model: dict[str, int] = {}
        for r in rows:
            total = r.step.input_tokens + r.step.output_tokens
            by_step[r.step.step] = by_step.get(r.step.step, 0) + total
            by_model[r.step.model] = by_model.get(r.step.model, 0) + total
        inp = sum(r.step.input_tokens for r in rows)
        out = sum(r.step.output_tokens for r in rows)
        return UsageReport(
            requests=len({r.request_id for r in rows}),
            input_tokens=inp,
            output_tokens=out,
            total_tokens=inp + out,
            by_step=by_step,
            by_model=by_model,
        )


@usage_stores.register("memory")
def build(container: Container) -> UsageStore:
    return MemoryUsageStore()
