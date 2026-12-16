"""Async Postgres pool (psycopg 3) with pgvector types registered on every connection."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from math import ceil

from pgvector.psycopg import register_vector_async
from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool


async def _configure(conn: AsyncConnection) -> None:
    await register_vector_async(conn)
    conn.row_factory = dict_row  # type: ignore[assignment]


class Database:
    def __init__(
        self,
        dsn: str,
        *,
        min_size: int = 1,
        max_size: int = 10,
        connect_timeout_seconds: float = 30.0,
    ) -> None:
        self._dsn = dsn
        self._connect_timeout = connect_timeout_seconds
        self._pool = AsyncConnectionPool(
            dsn,
            min_size=min_size,
            max_size=max_size,
            configure=_configure,
            open=False,
        )

    async def open(self) -> None:
        # The pool registers the pgvector type on connect, so the extension must exist first.
        async with await AsyncConnection.connect(
            self._dsn, autocommit=True, connect_timeout=ceil(self._connect_timeout)
        ) as conn:
            await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        await self._pool.open(wait=True, timeout=self._connect_timeout)

    async def close(self) -> None:
        await self._pool.close()

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[AsyncConnection]:
        async with self._pool.connection() as conn:
            yield conn

    async def ping(self) -> bool:
        async with self.connection() as conn:
            cur = await conn.execute("SELECT 1 AS ok")
            row = await cur.fetchone()
            return row is not None
