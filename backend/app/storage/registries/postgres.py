"""RepoRegistry over the ``repos`` table (psycopg 3 async). Deleting a repo cascades to its
chunks through the foreign key."""

from __future__ import annotations

import builtins
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from psycopg import sql
from psycopg.rows import dict_row

from app.schemas.repo import Repo, RepoSourceKind, RepoStatus
from app.storage.db import Database
from app.storage.interfaces import RepoRegistry, repo_registries

if TYPE_CHECKING:
    from app.container import Container

_COLUMNS = (
    "id, name, source, url, commit_sha, status, progress, file_count, chunk_count, error, "
    "created_at, updated_at"
)


class PostgresRepoRegistry:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def _fetch(self, query: str, params: tuple[Any, ...] = ()) -> builtins.list[Repo]:
        async with self._db.connection() as conn:
            cur = conn.cursor(row_factory=dict_row)
            await cur.execute(query, params)
            return [Repo.model_validate(row) for row in await cur.fetchall()]

    async def create(self, *, name: str, source: RepoSourceKind, url: str | None) -> Repo:
        rows = await self._fetch(
            f"INSERT INTO repos (id, name, source, url, status, progress) "  # noqa: S608 - constant columns
            f"VALUES (%s, %s, %s, %s, 'queued', 0) RETURNING {_COLUMNS}",
            (uuid4(), name, source, url),
        )
        return rows[0]

    async def get(self, repo_id: UUID) -> Repo | None:
        rows = await self._fetch(
            f"SELECT {_COLUMNS} FROM repos WHERE id = %s",  # noqa: S608 - constant columns
            (repo_id,),
        )
        return rows[0] if rows else None

    async def update(
        self,
        repo_id: UUID,
        *,
        status: RepoStatus | None = None,
        progress: float | None = None,
        file_count: int | None = None,
        chunk_count: int | None = None,
        commit_sha: str | None = None,
        error: str | None = None,
    ) -> None:
        fields = {
            "status": status,
            "progress": progress,
            "file_count": file_count,
            "chunk_count": chunk_count,
            "commit_sha": commit_sha,
            "error": error,
        }
        provided = {key: value for key, value in fields.items() if value is not None}
        assignments: builtins.list[sql.Composable] = [
            sql.SQL("{} = {}").format(sql.Identifier(key), sql.Placeholder(key)) for key in provided
        ]
        assignments.append(sql.SQL("updated_at = now()"))
        query = sql.SQL("UPDATE repos SET {} WHERE id = {}").format(
            sql.SQL(", ").join(assignments), sql.Placeholder("repo_id")
        )
        async with self._db.connection() as conn:
            await conn.execute(query, {**provided, "repo_id": repo_id})

    async def delete(self, repo_id: UUID) -> bool:
        async with self._db.connection() as conn:
            cur = await conn.execute("DELETE FROM repos WHERE id = %s", (repo_id,))
            return cur.rowcount > 0

    async def list(self) -> builtins.list[Repo]:
        return await self._fetch(
            f"SELECT {_COLUMNS} FROM repos ORDER BY created_at DESC, id"  # noqa: S608 - constant columns
        )


@repo_registries.register("postgres")
def build(container: Container) -> RepoRegistry:
    return PostgresRepoRegistry(container.db)
