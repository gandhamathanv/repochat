"""Shared SQL column list and row mapping for the Postgres-backed retrieval parts."""

from typing import Any

from psycopg import sql

from app.schemas.chunk import Chunk, ScoredChunk

COLUMN_NAMES = (
    "id",
    "repo_id",
    "path",
    "language",
    "kind",
    "symbol",
    "start_line",
    "end_line",
    "content",
    "commit_sha",
)
CHUNK_COLUMNS = sql.SQL(", ").join(sql.Identifier(c) for c in COLUMN_NAMES)


def chunk_from_row(row: dict[str, Any]) -> Chunk:
    return Chunk(
        id=row["id"],
        repo_id=row["repo_id"],
        path=row["path"],
        language=row["language"],
        kind=row["kind"],
        symbol=row["symbol"],
        start_line=row["start_line"],
        end_line=row["end_line"],
        content=row["content"],
        commit_sha=row["commit_sha"],
    )


def scored_from_rows(rows: list[dict[str, Any]], retriever: str) -> list[ScoredChunk]:
    return [
        ScoredChunk(chunk=chunk_from_row(r), score=float(r["score"]), retriever=retriever)
        for r in rows
    ]
