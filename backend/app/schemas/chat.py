"""Chat API request models and the typed events a chat pipeline yields.
The API layer serialises each event to one SSE frame: ``event: <type>`` + ``data: <json>``."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)

    @field_validator("content")
    @classmethod
    def content_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("content must not be blank")
        return value


MAX_MENTION_PATH_CHARS = 500


def normalize_repo_path(value: str) -> str:
    """Repo-relative POSIX path: ``./`` and duplicate ``/`` dropped, ``\\`` read as ``/``.
    Raises ValueError for NUL, absolute paths, ``..`` segments and empty paths."""
    if "\x00" in value:
        raise ValueError("path must not contain NUL")
    path = value.strip().replace("\\", "/")
    if path.startswith("/"):
        raise ValueError("path must be relative to the repository root")
    segments = [s for s in path.split("/") if s not in ("", ".")]
    if ".." in segments:
        raise ValueError("path must not contain '..'")
    if not segments:
        raise ValueError("path must not be empty")
    return "/".join(segments)


class Mention(BaseModel):
    """A file or folder the user pinned with ``@``; ``path`` is repo-relative, no trailing slash."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["file", "folder"]
    path: str = Field(min_length=1, max_length=MAX_MENTION_PATH_CHARS)

    @field_validator("path")
    @classmethod
    def normalize_path(cls, value: str) -> str:
        return normalize_repo_path(value)


class ChatRequest(BaseModel):
    repo_id: UUID
    messages: list[ChatMessage] = Field(min_length=1)
    mentions: list[Mention] = []

    @field_validator("messages")
    @classmethod
    def last_message_from_user(cls, value: list[ChatMessage]) -> list[ChatMessage]:
        if value[-1].role != "user":
            raise ValueError("last message must have role 'user'")
        return value

    @field_validator("mentions")
    @classmethod
    def unique_mentions(cls, value: list[Mention]) -> list[Mention]:
        return list(dict.fromkeys(value))


# ---- events (pipeline -> API -> SSE) ----


class Source(BaseModel):
    n: int = Field(ge=1, description="citation number used as [n] in the answer")
    path: str
    start_line: int
    end_line: int
    symbol: str | None = None
    language: str | None = None
    kind: str = "code"
    snippet: str
    url: str | None = Field(default=None, description="commit-pinned GitHub link, if any")


class Attempt(BaseModel):
    model: str
    outcome: Literal["ok", "rate_limited", "cooling", "over_budget", "error"]


class UsageStep(BaseModel):
    step: str  # "rewrite" | "answer"
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    estimated: bool = False
    latency_ms: int | None = None
    attempts: list[Attempt] = []


class UsageTotals(BaseModel):
    input: int = 0
    output: int = 0
    total: int = 0


class UsageSummary(BaseModel):
    request_id: str
    steps: list[UsageStep] = []
    total: UsageTotals = UsageTotals()


class SourcesEvent(BaseModel):
    type: Literal["sources"] = "sources"
    sources: list[Source]


class TokenEvent(BaseModel):
    type: Literal["token"] = "token"
    text: str


class UsageEvent(BaseModel):
    type: Literal["usage"] = "usage"
    usage: UsageSummary


class DoneEvent(BaseModel):
    type: Literal["done"] = "done"
    usage: UsageSummary | None = None
    timings_ms: dict[str, int] = {}
    refused: bool = False


class ErrorEvent(BaseModel):
    type: Literal["error"] = "error"
    code: str
    message: str
    retry_after: float | None = None


ChatEvent = SourcesEvent | TokenEvent | UsageEvent | DoneEvent | ErrorEvent
