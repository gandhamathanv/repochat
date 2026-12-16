"""Plain-SQL migrations: ``backend/migrations/NNN_name.sql`` applied in order, once,
each in its own transaction, tracked in ``schema_migrations``.

The vector column dimension is written into the SQL as ``{{EMBEDDING_DIM}}`` and filled from
config, so changing the embedding model is a config change plus a fresh database (or a new
migration)."""

import logging
from pathlib import Path

from psycopg import sql

from app.storage.db import Database

logger = logging.getLogger(__name__)

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"


def migration_files(directory: Path = MIGRATIONS_DIR) -> list[Path]:
    return sorted(p for p in directory.glob("*.sql") if p.name[:3].isdigit())


def render(text: str, embedding_dim: int) -> str:
    return text.replace("{{EMBEDDING_DIM}}", str(int(embedding_dim)))


async def apply_migrations(
    db: Database, embedding_dim: int, directory: Path = MIGRATIONS_DIR
) -> list[str]:
    applied: list[str] = []
    async with db.connection() as conn:
        await conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            " name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
        )
        await conn.commit()
        cur = await conn.execute("SELECT name FROM schema_migrations")
        done = {row["name"] for row in await cur.fetchall()}  # type: ignore[call-overload]
        for path in migration_files(directory):
            if path.name in done:
                continue
            statement = sql.SQL(render(path.read_text(), embedding_dim))  # type: ignore[arg-type,unused-ignore]
            async with conn.transaction():
                await conn.execute(statement)
                await conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,))
            logger.info("migration applied", extra={"migration": path.name})
            applied.append(path.name)
    return applied


async def vector_dim_in_db(db: Database) -> int | None:
    """Dimension of chunks.embedding as created in the database (for the /ready check)."""
    async with db.connection() as conn:
        cur = await conn.execute(
            "SELECT atttypmod AS dim FROM pg_attribute "
            "WHERE attrelid = 'chunks'::regclass AND attname = 'embedding'"
        )
        row = await cur.fetchone()
        return int(row["dim"]) if row else None  # type: ignore[call-overload]
