"""Files an ingest leaves on disk, and removing a repo together with them.

Nothing reads the checkout or the uploaded zip after ingest finishes (snippets are served from
``chunks.content``), so both are removed as soon as the job ends, whatever the outcome."""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import UUID

if TYPE_CHECKING:
    from app.container import Container


def ingest_job_name(repo_id: UUID) -> str:
    return f"ingest:{repo_id}"


def remove_repo_files(repos_dir: str, repo_id: UUID) -> None:
    base = Path(repos_dir)
    shutil.rmtree(base / str(repo_id), ignore_errors=True)
    (base / "uploads" / f"{repo_id}.zip").unlink(missing_ok=True)


async def delete_repo(container: Container, repo_id: UUID) -> bool:
    """Stop a running ingest, delete the repo row, then remove its files. False if unknown."""
    await container.job_runner.cancel(ingest_job_name(repo_id))
    deleted = await container.repo_registry.delete(repo_id)
    await asyncio.to_thread(remove_repo_files, container.settings.repos_dir, repo_id)
    return deleted
