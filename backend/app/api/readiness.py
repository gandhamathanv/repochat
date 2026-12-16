"""Embedding warm-up tracking and the checks behind ``GET /ready``."""

import asyncio
import logging
from dataclasses import dataclass
from typing import Literal

from app.container import Container
from app.storage.db import Database
from app.storage.migrations import migration_files, vector_dim_in_db

logger = logging.getLogger(__name__)


@dataclass
class WarmupState:
    status: Literal["pending", "ready", "failed"] = "pending"


async def warm_embedder(container: Container, state: WarmupState) -> None:
    try:
        await asyncio.to_thread(container.embedder.embed_query, "warmup")
    except Exception:
        logger.exception("embedding model warm-up failed")
        state.status = "failed"
    else:
        state.status = "ready"


async def applied_migrations(db: Database) -> set[str]:
    async with db.connection() as conn:
        cur = await conn.execute("SELECT name FROM schema_migrations")
        return {row["name"] for row in await cur.fetchall()}  # type: ignore[call-overload]


async def database_checks(db: Database, embedding_dim: int) -> dict[str, bool]:
    try:
        reachable = await db.ping()
        applied = await applied_migrations(db) if reachable else set()
        dim = await vector_dim_in_db(db) if reachable else None
    except Exception:
        logger.exception("readiness database check failed")
        return {"database": False, "migrations": False, "vector_dim": False}
    expected = {path.name for path in migration_files()}
    return {
        "database": reachable,
        "migrations": expected <= applied,
        "vector_dim": dim == embedding_dim,
    }


async def run_checks(container: Container, warmup: WarmupState) -> dict[str, bool]:
    settings = container.settings
    checks = await database_checks(container.db, settings.embedding_dim)
    checks["embedding_model"] = warmup.status == "ready"
    key = settings.gemini_api_key
    checks["llm_key"] = key is not None and bool(key.get_secret_value())
    return checks
