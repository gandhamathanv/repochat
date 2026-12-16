"""Usage store backed by the ``llm_usage`` table (migration 002): one row per LLM call."""

from datetime import datetime
from typing import Any, cast
from uuid import UUID

from psycopg import sql
from psycopg.types.json import Jsonb

from app.container import Container
from app.storage.db import Database
from app.usage.interfaces import UsageReport, UsageStore, usage_stores
from app.usage.tracker import RecordingTracker

_INSERT = (
    "INSERT INTO llm_usage (request_id, repo_id, step, model, input_tokens, output_tokens,"
    " total_tokens, estimated, latency_ms, attempts)"
    " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
)


class PostgresUsageTracker(RecordingTracker):
    def __init__(self, db: Database, request_id: str, repo_id: UUID | None) -> None:
        super().__init__(request_id)
        self._db = db
        self._repo_id = repo_id
        self._flushed = 0

    async def flush(self) -> None:
        pending = self.steps[self._flushed :]
        if not pending:
            return
        rows = [
            (
                self.request_id,
                self._repo_id,
                s.step,
                s.model,
                s.input_tokens,
                s.output_tokens,
                s.input_tokens + s.output_tokens,
                s.estimated,
                s.latency_ms,
                Jsonb([a.model_dump() for a in s.attempts]),
            )
            for s in pending
        ]
        async with self._db.connection() as conn, conn.cursor() as cur:
            await cur.executemany(_INSERT, rows)
        self._flushed = len(self.steps)


def _filters(repo_id: UUID | None, since: datetime | None) -> tuple[sql.Composable, list[Any]]:
    clauses: list[sql.Composable] = [sql.SQL("TRUE")]
    params: list[Any] = []
    if repo_id is not None:
        clauses.append(sql.SQL("repo_id = %s"))
        params.append(repo_id)
    if since is not None:
        clauses.append(sql.SQL("created_at >= %s"))
        params.append(since)
    return sql.SQL(" AND ").join(clauses), params


class PostgresUsageStore:
    def __init__(self, db: Database) -> None:
        self._db = db

    def new_tracker(self, request_id: str, repo_id: UUID | None) -> PostgresUsageTracker:
        return PostgresUsageTracker(self._db, request_id, repo_id)

    async def report(self, repo_id: UUID | None, since: datetime | None) -> UsageReport:
        where, params = _filters(repo_id, since)
        totals_q = sql.SQL(
            "SELECT count(DISTINCT request_id) AS requests,"
            " coalesce(sum(input_tokens), 0) AS input_tokens,"
            " coalesce(sum(output_tokens), 0) AS output_tokens,"
            " coalesce(sum(total_tokens), 0) AS total_tokens"
            " FROM llm_usage WHERE {}"
        ).format(where)
        async with self._db.connection() as conn:
            cur = await conn.execute(totals_q, params)
            totals = cast(dict[str, Any], await cur.fetchone())
            by_step = await self._grouped(conn, "step", where, params)
            by_model = await self._grouped(conn, "model", where, params)
        return UsageReport(
            requests=int(totals["requests"]),
            input_tokens=int(totals["input_tokens"]),
            output_tokens=int(totals["output_tokens"]),
            total_tokens=int(totals["total_tokens"]),
            by_step=by_step,
            by_model=by_model,
        )

    @staticmethod
    async def _grouped(
        conn: Any, column: str, where: sql.Composable, params: list[Any]
    ) -> dict[str, int]:
        query = sql.SQL(
            "SELECT {col} AS key, sum(total_tokens) AS tokens FROM llm_usage WHERE {where}"
            " GROUP BY {col}"
        ).format(col=sql.Identifier(column), where=where)
        cur = await conn.execute(query, params)
        rows = cast(list[dict[str, Any]], await cur.fetchall())
        return {str(r["key"]): int(r["tokens"]) for r in rows}


@usage_stores.register("postgres")
def build(container: Container) -> UsageStore:
    return PostgresUsageStore(container.db)
