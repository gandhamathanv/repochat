"""Real-Postgres fixtures (docker compose `db`, already migrated). Each test gets a fresh repo
row; chunks cascade on delete, llm_usage rows are removed explicitly."""

from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import pytest

from app.storage.db import Database
from app.storage.migrations import vector_dim_in_db

pytestmark = pytest.mark.db


@pytest.fixture
async def db(database_url: str) -> AsyncIterator[Database]:
    database = Database(database_url, min_size=1, max_size=4)
    await database.open()
    try:
        yield database
    finally:
        await database.close()


@pytest.fixture
async def dim(db: Database) -> int:
    value = await vector_dim_in_db(db)
    assert value is not None, "migrations not applied: start the backend once or apply them"
    return value


@pytest.fixture
async def repo_id(db: Database) -> AsyncIterator[UUID]:
    rid = uuid4()
    async with db.connection() as conn:
        await conn.execute(
            "INSERT INTO repos (id, name, source, url, status)"
            " VALUES (%s, %s, 'github', %s, 'ready')",
            (rid, f"test-{rid}", "https://github.com/o/r"),
        )
    try:
        yield rid
    finally:
        async with db.connection() as conn:
            await conn.execute("DELETE FROM llm_usage WHERE repo_id = %s", (rid,))
            await conn.execute("DELETE FROM repos WHERE id = %s", (rid,))
