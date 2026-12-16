"""Chunks + vectors in Postgres (``chunks.embedding``), cosine search over the HNSW index.

``replace`` deletes and re-inserts a repo's chunks in ONE transaction, so readers never see a
half-written index. HNSW applies the ``repo_id`` filter after the index scan; iterative scans
(pgvector >= 0.8) keep scanning until ``k`` rows of this repo are found."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any, cast
from uuid import UUID

from pgvector import Vector as PgVector
from psycopg import sql

from app.retrieval.interfaces import Vector, VectorStore, vector_stores
from app.retrieval.rows import CHUNK_COLUMNS, COLUMN_NAMES, scored_from_rows
from app.schemas.chunk import Chunk, ScoredChunk
from app.storage.db import Database

if TYPE_CHECKING:
    from app.container import Container

MIN_EF_SEARCH = 40  # pgvector's default hnsw.ef_search; raised for larger k
INSERT_BATCH = 500

_INSERT = sql.SQL("INSERT INTO chunks ({cols}, embedding) VALUES ({values})").format(
    cols=CHUNK_COLUMNS,
    values=sql.SQL(", ").join(sql.Placeholder() for _ in range(len(COLUMN_NAMES) + 1)),
)
_QUERY = sql.SQL(
    "SELECT {cols}, 1 - (embedding <=> %(v)s) AS score FROM chunks"
    " WHERE repo_id = %(repo_id)s ORDER BY embedding <=> %(v)s LIMIT %(k)s"
).format(cols=CHUNK_COLUMNS)


def _row(chunk: Chunk, vector: Vector) -> tuple[Any, ...]:
    return (
        chunk.id,
        chunk.repo_id,
        chunk.path,
        chunk.language,
        chunk.kind,
        chunk.symbol,
        chunk.start_line,
        chunk.end_line,
        chunk.content,
        chunk.commit_sha,
        PgVector(vector),
    )


class PgVectorStore:
    def __init__(self, db: Database, dim: int) -> None:
        self._db = db
        self._dim = dim

    async def replace(
        self, repo_id: UUID, chunks: Sequence[Chunk], vectors: Sequence[Vector]
    ) -> None:
        if len(chunks) != len(vectors):
            raise ValueError(f"{len(chunks)} chunks but {len(vectors)} vectors")
        if any(c.repo_id != repo_id for c in chunks):
            raise ValueError("every chunk must belong to the repo being replaced")
        if any(len(v) != self._dim for v in vectors):
            raise ValueError(f"every vector must have {self._dim} dimensions")
        rows = [_row(c, v) for c, v in zip(chunks, vectors, strict=True)]
        async with self._db.connection() as conn, conn.transaction(), conn.cursor() as cur:
            await cur.execute("DELETE FROM chunks WHERE repo_id = %s", (repo_id,))
            for start in range(0, len(rows), INSERT_BATCH):
                await cur.executemany(_INSERT, rows[start : start + INSERT_BATCH])

    async def query(self, repo_id: UUID, vector: Vector, k: int) -> list[ScoredChunk]:
        if k <= 0:
            return []
        ef_search = max(MIN_EF_SEARCH, k * 2)
        async with self._db.connection() as conn, conn.transaction():
            await conn.execute(
                "SELECT set_config('hnsw.ef_search', %s, true),"
                " set_config('hnsw.iterative_scan', 'relaxed_order', true)",
                (str(ef_search),),
            )
            cur = await conn.execute(_QUERY, {"v": PgVector(vector), "repo_id": repo_id, "k": k})
            rows = cast(list[dict[str, Any]], await cur.fetchall())
        # relaxed_order may return slightly out-of-order rows; restore exact score order.
        rows.sort(key=lambda r: float(r["score"]), reverse=True)
        return scored_from_rows(rows, retriever="vector")

    async def delete(self, repo_id: UUID) -> None:
        async with self._db.connection() as conn:
            await conn.execute("DELETE FROM chunks WHERE repo_id = %s", (repo_id,))


@vector_stores.register("pgvector")
def build(container: Container) -> VectorStore:
    return PgVectorStore(container.db, container.settings.embedding_dim)
