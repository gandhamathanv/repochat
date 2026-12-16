"""Keyword search with Postgres full-text search over the generated ``chunks.tsv`` column
(symbol + path weighted A, content weighted B; 'simple' config so identifiers are not stemmed).

Every word of the question must match first (hits labelled ``KEYWORD_ALL_WORDS``); if that yields
fewer than ``k`` hits, the rest is topped up with any-term matches (``KEYWORD_ANY_TERM``), so the
retriever can tell a strong match from a weak one without losing keyword recall."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any, cast
from uuid import UUID

from psycopg import sql

from app.retrieval.interfaces import (
    KEYWORD_ALL_WORDS,
    KEYWORD_ANY_TERM,
    KeywordIndex,
    keyword_indexes,
)
from app.retrieval.query_terms import build_tsquery
from app.retrieval.rows import CHUNK_COLUMNS, scored_from_rows
from app.schemas.chunk import Chunk, ScoredChunk
from app.storage.db import Database

if TYPE_CHECKING:
    from app.container import Container

_QUERY = sql.SQL(
    "SELECT {cols}, ts_rank_cd(tsv, q) AS score"
    " FROM chunks, to_tsquery('simple', %(q)s) AS q"
    " WHERE repo_id = %(repo_id)s AND tsv @@ q"
    " ORDER BY score DESC LIMIT %(k)s"
).format(cols=CHUNK_COLUMNS)


class PostgresFullTextIndex:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def index(self, repo_id: UUID, chunks: Sequence[Chunk]) -> None:
        """No-op: ``tsv`` is a generated column, written with the chunk itself."""

    async def query(self, repo_id: UUID, text: str, k: int) -> list[ScoredChunk]:
        all_words = build_tsquery(text, mode="all")
        if not all_words or k <= 0:
            return []
        hits = await self._search(repo_id, all_words, k, KEYWORD_ALL_WORDS)
        any_term = build_tsquery(text, mode="any")
        if len(hits) >= k or any_term == all_words:
            return hits
        seen = {h.chunk.id for h in hits}
        extra = await self._search(repo_id, any_term, k, KEYWORD_ANY_TERM)
        return [*hits, *(h for h in extra if h.chunk.id not in seen)][:k]

    async def _search(self, repo_id: UUID, tsquery: str, k: int, label: str) -> list[ScoredChunk]:
        async with self._db.connection() as conn:
            cur = await conn.execute(_QUERY, {"q": tsquery, "repo_id": repo_id, "k": k})
            rows = cast(list[dict[str, Any]], await cur.fetchall())
        return scored_from_rows(rows, retriever=label)

    async def delete(self, repo_id: UUID) -> None:
        """No-op: rows are removed by the vector store / repo cascade."""


@keyword_indexes.register("postgres_fts")
def build(container: Container) -> KeywordIndex:
    return PostgresFullTextIndex(container.db)
