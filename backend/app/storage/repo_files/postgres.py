"""RepoFiles over the ``chunks`` table.

``chunks_for`` ranks by exact cosine distance (``ORDER BY score``, not the HNSW operator): the HNSW
index is approximate and post-filters, which would drop rows when only a few files match."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any, cast
from uuid import UUID

from pgvector import Vector as PgVector
from psycopg import sql

from app.retrieval.rows import COLUMN_NAMES, scored_from_rows
from app.schemas.chunk import ScoredChunk
from app.schemas.repo import FileContent, RepoFile
from app.storage.db import Database
from app.storage.interfaces import RepoFiles, repo_files

if TYPE_CHECKING:
    from app.container import Container

logger = logging.getLogger(__name__)

INSERT_BATCH = 200

# Every stored file is listed (README, manifests, ... included even if they only produced a
# repo-fact chunk); synthetic fact paths like "<repo>" have no stored content, so they never appear.
_LIST = (
    "SELECT f.path, f.language, count(c.id)::int AS chunk_count FROM file_contents f"
    " LEFT JOIN chunks c ON c.repo_id = f.repo_id AND c.path = f.path"
    " WHERE f.repo_id = %s GROUP BY f.path, f.language ORDER BY f.path"
)
_DELETE_CONTENTS = "DELETE FROM file_contents WHERE repo_id = %s"
_INSERT_CONTENT = (
    "INSERT INTO file_contents (repo_id, path, language, content, line_count)"
    " VALUES (%s, %s, %s, %s, %s)"
)
_GET_CONTENT = (
    "SELECT path, language, content, line_count FROM file_contents WHERE repo_id = %s AND path = %s"
)
# Each requested file / folder is a "target"; chunks are ranked by cosine within every target they
# belong to, then a chunk keeps its best rank. Best-of-each-target chunks (rn = 1) come first so no
# target is crowded out by another, then the rest by score.
_CHUNKS_FOR = sql.SQL(
    "WITH targets AS ("
    " SELECT f AS target, f AS exact_path, NULL::text AS pattern"
    " FROM unnest(%(files)s::text[]) AS f"
    " UNION ALL SELECT p, NULL, pat"
    " FROM unnest(%(prefixes)s::text[], %(patterns)s::text[]) AS u(p, pat)"
    "), ranked AS ("
    " SELECT DISTINCT ON (c.id) {cols}, 1 - (c.embedding <=> %(v)s) AS score,"
    " row_number() OVER (PARTITION BY t.target ORDER BY c.embedding <=> %(v)s) AS rn"
    " FROM chunks c JOIN targets t ON (c.path = t.exact_path OR c.path LIKE t.pattern)"
    " WHERE c.repo_id = %(repo_id)s"
    " ORDER BY c.id, rn"
    ") SELECT * FROM ranked ORDER BY (rn > 1), score DESC, path, start_line LIMIT %(limit)s"
).format(cols=sql.SQL(", ").join(sql.SQL("c.") + sql.Identifier(n) for n in COLUMN_NAMES))


def like_prefix_pattern(prefix: str) -> str:
    """``LIKE`` pattern matching everything under ``prefix``, with its wildcards taken literally."""
    escaped = prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"{escaped}%"


def _log_unmatched(
    files: Sequence[str], folder_prefixes: Sequence[str], chunks: Sequence[ScoredChunk]
) -> None:
    paths = {c.chunk.path for c in chunks}
    missing = [f for f in files if f not in paths] + [
        p for p in folder_prefixes if not any(path.startswith(p) for path in paths)
    ]
    if missing:
        logger.info("mentions matched no indexed file; ignored", extra={"mentions": missing})


class PostgresRepoFiles:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def list_files(self, repo_id: UUID) -> list[RepoFile]:
        async with self._db.connection() as conn:
            cur = await conn.execute(_LIST, (repo_id,))
            rows = cast(list[dict[str, Any]], await cur.fetchall())
        return [RepoFile.model_validate(row) for row in rows]

    async def chunks_for(
        self,
        repo_id: UUID,
        files: Sequence[str],
        folder_prefixes: Sequence[str],
        vector: list[float],
        limit: int,
    ) -> list[ScoredChunk]:
        if limit <= 0 or not (files or folder_prefixes):
            return []
        params = {
            "v": PgVector(vector),
            "repo_id": repo_id,
            "files": list(files),
            "prefixes": list(folder_prefixes),
            "patterns": [like_prefix_pattern(p) for p in folder_prefixes],
            "limit": limit,
        }
        async with self._db.connection() as conn:
            cur = await conn.execute(_CHUNKS_FOR, params)
            rows = cast(list[dict[str, Any]], await cur.fetchall())
        chunks = scored_from_rows(rows, retriever="pinned")
        _log_unmatched(files, folder_prefixes, chunks)
        return chunks

    async def replace_contents(self, repo_id: UUID, files: Sequence[FileContent]) -> None:
        rows = [(repo_id, f.path, f.language, f.content, f.line_count) for f in files]
        async with self._db.connection() as conn, conn.transaction(), conn.cursor() as cur:
            await cur.execute(_DELETE_CONTENTS, (repo_id,))
            for start in range(0, len(rows), INSERT_BATCH):
                await cur.executemany(_INSERT_CONTENT, rows[start : start + INSERT_BATCH])

    async def get_content(self, repo_id: UUID, path: str) -> FileContent | None:
        async with self._db.connection() as conn:
            cur = await conn.execute(_GET_CONTENT, (repo_id, path))
            row = cast(dict[str, Any] | None, await cur.fetchone())
        return FileContent.model_validate(row) if row else None


@repo_files.register("postgres")
def build(container: Container) -> RepoFiles:
    return PostgresRepoFiles(container.db)
