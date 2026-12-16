"""PostgresRepoRegistry against the docker `db` service (skipped without TEST_DATABASE_URL)."""

from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import psycopg
import pytest

from app.core.config import Settings
from app.storage.db import Database
from app.storage.migrations import apply_migrations
from app.storage.registries.postgres import PostgresRepoRegistry

pytestmark = pytest.mark.db


@pytest.fixture
async def db(database_url: str, settings: Settings) -> AsyncIterator[Database]:
    database = Database(database_url, min_size=1, max_size=2)
    await database.open()
    await apply_migrations(database, settings.embedding_dim)
    try:
        yield database
    finally:
        await database.close()


@pytest.fixture
async def registry(db: Database) -> AsyncIterator[PostgresRepoRegistry]:
    """Each test only touches rows it created; they are removed afterwards."""
    reg = PostgresRepoRegistry(db)
    before = {r.id for r in await reg.list()}
    yield reg
    for repo in await reg.list():
        if repo.id not in before and repo.name.startswith(TEST_PREFIX):
            await reg.delete(repo.id)


TEST_PREFIX = f"test-registry-{uuid4().hex[:8]}-"


async def committed_row(database_url: str, repo_id: UUID) -> tuple[object, ...] | None:
    async with await psycopg.AsyncConnection.connect(database_url) as conn:
        cur = await conn.execute(
            "SELECT status, progress, file_count, error FROM repos WHERE id = %s", (repo_id,)
        )
        return await cur.fetchone()


async def test_create_returns_queued_repo(registry: PostgresRepoRegistry) -> None:
    repo = await registry.create(
        name=TEST_PREFIX + "o/r", source="github", url="https://github.com/o/r"
    )
    assert (repo.status, repo.progress, repo.chunk_count) == ("queued", 0, 0)
    assert await registry.get(repo.id) == repo


async def test_update_changes_only_provided_fields_and_commits(
    registry: PostgresRepoRegistry, database_url: str
) -> None:
    repo = await registry.create(name=TEST_PREFIX + "z", source="zip", url=None)
    await registry.update(repo.id, status="parsing", progress=0.25)
    await registry.update(repo.id, file_count=7)
    assert await committed_row(database_url, repo.id) == ("parsing", 0.25, 7, None)
    updated = await registry.get(repo.id)
    assert updated is not None
    assert updated.updated_at >= repo.updated_at


async def test_list_is_newest_first(registry: PostgresRepoRegistry) -> None:
    first = await registry.create(name=TEST_PREFIX + "first", source="zip", url=None)
    second = await registry.create(name=TEST_PREFIX + "second", source="zip", url=None)
    ids = [r.id for r in await registry.list()]
    assert ids.index(second.id) < ids.index(first.id)


async def test_delete_reports_whether_repo_existed(registry: PostgresRepoRegistry) -> None:
    repo = await registry.create(name=TEST_PREFIX + "gone", source="zip", url=None)
    assert await registry.delete(repo.id) is True
    assert await registry.delete(repo.id) is False
    assert await registry.get(repo.id) is None
    assert await registry.get(uuid4()) is None
