"""Startup recovery: ingest jobs run in-process, so a restart (or --reload) kills them.
Repos left in a non-terminal status would make the UI poll forever; mark them failed."""

import logging

from app.storage.interfaces import RepoRegistry

logger = logging.getLogger(__name__)

IN_PROGRESS = frozenset({"queued", "fetching", "parsing", "embedding"})
INTERRUPTED_MESSAGE = (
    "Ingestion was interrupted by a server restart. Please add the repository again."
)


async def fail_interrupted_ingests(registry: RepoRegistry) -> int:
    failed = 0
    for repo in await registry.list():
        if repo.status in IN_PROGRESS:
            await registry.update(repo.id, status="failed", error=INTERRUPTED_MESSAGE)
            failed += 1
    if failed:
        logger.warning("marked interrupted ingests as failed", extra={"count": failed})
    return failed
