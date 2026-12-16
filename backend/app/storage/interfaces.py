from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from app.core.registry import Registry
from app.schemas.chunk import ScoredChunk
from app.schemas.repo import FileContent, Repo, RepoFile, RepoSourceKind, RepoStatus


class RepoRegistry(Protocol):
    async def create(self, *, name: str, source: RepoSourceKind, url: str | None) -> Repo: ...

    async def get(self, repo_id: UUID) -> Repo | None: ...

    async def list(self) -> list[Repo]: ...

    async def update(
        self,
        repo_id: UUID,
        *,
        status: RepoStatus | None = None,
        progress: float | None = None,
        file_count: int | None = None,
        chunk_count: int | None = None,
        commit_sha: str | None = None,
        error: str | None = None,
    ) -> None: ...

    async def delete(self, repo_id: UUID) -> bool:
        """Delete the repo and (via FK cascade) its chunks. Return False if it did not exist."""
        ...


class RepoFiles(Protocol):
    """The indexed files of a repo: what ``@`` can point at, and the chunks behind a mention."""

    async def list_files(self, repo_id: UUID) -> list[RepoFile]:
        """Every indexed file (repo facts excluded), ordered by path."""
        ...

    async def chunks_for(
        self,
        repo_id: UUID,
        files: Sequence[str],
        folder_prefixes: Sequence[str],
        vector: list[float],
        limit: int,
    ) -> list[ScoredChunk]:
        """Chunks of the exact ``files`` or under any ``folder_prefixes`` (``"api/"`` form), at most
        ``limit``. Every file / folder that has chunks is represented by its best chunk (cosine to
        ``vector``) when ``limit`` allows, the remaining slots go to the best of the rest. Repo
        facts are excluded."""
        ...

    async def replace_contents(self, repo_id: UUID, files: Sequence[FileContent]) -> None:
        """Swap the stored full text of the repo's files for ``files`` in one transaction."""
        ...

    async def get_content(self, repo_id: UUID, path: str) -> FileContent | None:
        """The stored file (``url`` unset), or None if the path was not stored."""
        ...


repo_registries: Registry[RepoRegistry] = Registry("repo registry", "app.storage.registries")
repo_files: Registry[RepoFiles] = Registry("repo files", "app.storage.repo_files")
