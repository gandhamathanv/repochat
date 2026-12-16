"""Fetch the repo-fact chunks (routes, manifests, file tree, README) that best match a question.

Used by the hybrid retriever for endpoint / dependency / structure questions: these are
answered by a handful of extracted facts that plain similarity search often misses."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast
from uuid import UUID

from psycopg import sql

from app.retrieval.interfaces import QueryIntent, RepoFactsSource, repo_facts_sources
from app.retrieval.query_terms import build_tsquery
from app.retrieval.rows import CHUNK_COLUMNS, scored_from_rows
from app.schemas.chunk import ScoredChunk
from app.storage.db import Database

if TYPE_CHECKING:
    from app.container import Container

# Words that describe each kind of fact, added to the question's own terms.
INTENT_TERMS: dict[QueryIntent, tuple[str, ...]] = {
    "endpoints": ("route", "routes", "endpoint", "endpoints", "api", "router"),
    "dependencies": (
        "dependencies",
        "dependency",
        "requirements",
        "package",
        "pyproject",
        "manifest",
    ),
    "structure": ("tree", "structure", "readme", "layout", "directory"),
    "code": (),
}

_QUERY = sql.SQL(
    "SELECT {cols}, ts_rank_cd(tsv, to_tsquery('simple', %(q)s)) AS score"
    " FROM chunks WHERE repo_id = %(repo_id)s AND kind = 'repo_fact'"
    " ORDER BY score DESC, path LIMIT %(limit)s"
).format(cols=CHUNK_COLUMNS)


class PostgresRepoFacts:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def __call__(
        self, repo_id: UUID, question: str, intent: QueryIntent, limit: int
    ) -> list[ScoredChunk]:
        tsquery = build_tsquery(question, INTENT_TERMS[intent])
        if not tsquery or limit <= 0:
            return []
        async with self._db.connection() as conn:
            cur = await conn.execute(_QUERY, {"q": tsquery, "repo_id": repo_id, "limit": limit})
            rows = cast(list[dict[str, Any]], await cur.fetchall())
        return scored_from_rows(rows, retriever="repo_fact")


@repo_facts_sources.register("postgres")
def build(container: Container) -> RepoFactsSource:
    return PostgresRepoFacts(container.db)
