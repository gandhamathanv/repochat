"""Ingestion contracts. Each part has a registry; implementations live in the sub-packages."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from uuid import UUID

from app.core.registry import Registry
from app.schemas.chunk import ChunkDraft
from app.schemas.repo import Repo, RepoSource


@dataclass(frozen=True)
class FetchedRepo:
    root: Path
    name: str
    commit_sha: str | None = None
    url: str | None = None


@dataclass(frozen=True)
class SourceFile:
    path: str  # repo-relative, POSIX separators
    abs_path: Path
    language: str | None  # tree-sitter language name, or None for plain text
    size_bytes: int


class SourceFetcher(Protocol):
    async def fetch(self, source: RepoSource, dest: Path) -> FetchedRepo:
        """Materialise the repository under ``dest``. Raise IngestError with a user-safe message."""
        ...


# Walk a fetched repo and return the files worth indexing (limits, .gitignore, skip lists).
FileFilter = Callable[[Path], list[SourceFile]]

# Split one file's text into chunks.
Chunker = Callable[[SourceFile, str], list[ChunkDraft]]

# Produce repo-level fact chunks (dependencies, routes, file tree, README...).
FactExtractor = Callable[[Path, Sequence[SourceFile]], list[ChunkDraft]]

# Mask secrets in text before it is embedded or sent to an LLM.
SecretMasker = Callable[[str], str]


class JobRunner(Protocol):
    def submit(self, name: str, job: Callable[[], object]) -> None:
        """Run ``job`` (a coroutine function) in the background. Must log and swallow nothing:
        failures are recorded by the job itself on the repo row."""
        ...

    async def cancel(self, name: str) -> bool:
        """Cancel the job called ``name`` and wait until it has stopped. False if not running."""
        ...

    async def shutdown(self) -> None: ...


class IngestService(Protocol):
    async def create_from_url(self, url: str) -> Repo:
        """Register a GitHub repo, schedule its ingestion and return the new (queued) row."""
        ...

    async def create_from_upload(self, saved_zip: Path, name: str) -> Repo:
        """Register an uploaded zip, take ownership of ``saved_zip`` (moved next to itself under
        the repo id; removed if registration fails), schedule ingestion, return the new row."""
        ...

    async def start(self, repo_id: UUID, source: RepoSource) -> None:
        """Schedule ingestion; return immediately. Progress is written to the RepoRegistry."""
        ...

    async def delete(self, repo_id: UUID) -> bool:
        """Cancel a running ingest for the repo, delete its row and files. False if unknown."""
        ...


fetchers: Registry[SourceFetcher] = Registry("source fetcher", "app.ingestion.fetchers")
file_filters: Registry[FileFilter] = Registry("file filter", "app.ingestion.file_filters")
chunkers: Registry[Chunker] = Registry("chunker", "app.ingestion.chunkers")
fact_extractors: Registry[FactExtractor] = Registry(
    "fact extractor", "app.ingestion.fact_extractors"
)
secret_maskers: Registry[SecretMasker] = Registry("secret masker", "app.ingestion.secret_maskers")
job_runners: Registry[JobRunner] = Registry("job runner", "app.ingestion.job_runners")
ingest_services: Registry[IngestService] = Registry("ingest service", "app.ingestion.services")
