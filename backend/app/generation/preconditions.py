"""Checks that must pass before a chat request starts streaming."""

from uuid import UUID

from app.core.errors import NotFoundError, RepoNotReadyError
from app.schemas.repo import Repo
from app.storage.interfaces import RepoRegistry


async def ensure_repo_ready(registry: RepoRegistry, repo_id: UUID) -> Repo:
    """Return the repo; raise NotFoundError (unknown id) or RepoNotReadyError (not indexed yet)."""
    repo = await registry.get(repo_id)
    if repo is None:
        raise NotFoundError("Repository not found.")
    if repo.status != "ready":
        raise RepoNotReadyError()
    return repo
