from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

RepoSourceKind = Literal["github", "zip"]
RepoStatus = Literal["queued", "fetching", "parsing", "embedding", "ready", "failed"]

GITHUB_URL_PATTERN = r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?(\.git)?/?$"


class Repo(BaseModel):
    id: UUID
    name: str
    source: RepoSourceKind
    url: str | None = None
    commit_sha: str | None = None
    status: RepoStatus
    progress: float = Field(ge=0, le=1)
    file_count: int = 0
    chunk_count: int = 0
    error: str | None = None
    created_at: datetime
    updated_at: datetime


class CreateRepoFromUrl(BaseModel):
    url: str = Field(pattern=GITHUB_URL_PATTERN, max_length=300)

    @field_validator("url")
    @classmethod
    def strip_trailing(cls, value: str) -> str:
        return value.rstrip("/").removesuffix(".git")


class RepoSource(BaseModel):
    """What the ingest pipeline fetches: a GitHub URL or a path to an uploaded zip on disk."""

    kind: RepoSourceKind
    url: str | None = None
    zip_path: str | None = None


class RepoFile(BaseModel):
    path: str
    language: str | None = None
    chunk_count: int = Field(ge=1)


class RepoFilesResponse(BaseModel):
    files: list[RepoFile]


class FileContent(BaseModel):
    """A whole indexed file (secrets already masked). ``url`` is filled by the API, not stored."""

    path: str
    language: str | None = None
    line_count: int = Field(ge=0)
    content: str
    url: str | None = Field(default=None, description="commit-pinned GitHub link, if any")
