import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import chat, health, repos, usage
from app.api.errors import register_error_handlers
from app.api.readiness import WarmupState, warm_embedder
from app.api.uploads import CSRF_HEADER, UploadGuardMiddleware
from app.container import Container
from app.core.config import Settings, get_settings
from app.core.logging import RequestIdMiddleware, configure_logging
from app.ingestion.recovery import fail_interrupted_ingests
from app.storage.db import Database
from app.storage.migrations import apply_migrations

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None, container: Container | None = None) -> FastAPI:
    """Build the app. Without ``container`` the database is opened and a real Container built in
    the lifespan (so importing this module needs neither env vars nor a database)."""
    settings = settings or (container.settings if container else get_settings())
    configure_logging(settings.log_level)
    injected = container

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if injected is not None:
            yield
            return
        db = Database(
            settings.database_url,
            min_size=settings.db_pool_min,
            max_size=settings.db_pool_max,
            connect_timeout_seconds=settings.db_connect_timeout_seconds,
        )
        await db.open()
        built = Container(settings, db)
        warmup_task: asyncio.Task[None] | None = None
        try:
            await apply_migrations(db, settings.embedding_dim)
            await fail_interrupted_ingests(built.repo_registry)
            app.state.container = built
            warmup_task = asyncio.create_task(warm_embedder(built, app.state.warmup))
            yield
        finally:
            if warmup_task is not None:
                warmup_task.cancel()
            if "job_runner" in built.__dict__:
                await built.job_runner.shutdown()
            await db.close()

    app = FastAPI(title="RepoChat API", lifespan=lifespan)
    app.state.warmup = WarmupState()
    if injected is not None:
        app.state.container = injected

    app.add_middleware(UploadGuardMiddleware, max_bytes=settings.max_repo_mb * 1024 * 1024)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type", "X-Request-ID", CSRF_HEADER],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(RequestIdMiddleware)
    register_error_handlers(app)
    for router in (health.router, repos.router, chat.router, usage.router):
        app.include_router(router)
    return app


app = create_app()
