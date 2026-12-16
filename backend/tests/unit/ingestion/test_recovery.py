from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.ingestion.recovery import INTERRUPTED_MESSAGE, fail_interrupted_ingests
from app.schemas.repo import Repo, RepoStatus


def _repo(status: RepoStatus) -> Repo:
    now = datetime.now(UTC)
    return Repo(
        id=uuid4(),
        name="o/r",
        source="github",
        status=status,
        progress=0.3,
        created_at=now,
        updated_at=now,
    )


class FakeRegistry:
    def __init__(self, repos: list[Repo]) -> None:
        self.repos = repos
        self.updates: list[tuple[UUID, dict[str, object]]] = []

    async def list(self) -> list[Repo]:
        return self.repos

    async def update(self, repo_id: UUID, **fields: object) -> None:
        self.updates.append((repo_id, fields))


async def test_marks_only_in_progress_repos_failed() -> None:
    repos = [_repo(s) for s in ("queued", "fetching", "parsing", "embedding", "ready", "failed")]
    registry = FakeRegistry(repos)

    count = await fail_interrupted_ingests(registry)  # type: ignore[arg-type]

    assert count == 4
    assert [rid for rid, _ in registry.updates] == [r.id for r in repos[:4]]
    assert all(f == {"status": "failed", "error": INTERRUPTED_MESSAGE} for _, f in registry.updates)
