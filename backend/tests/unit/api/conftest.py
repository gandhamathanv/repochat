import asyncio
from collections.abc import AsyncGenerator, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.uploads import CSRF_HEADER, CSRF_VALUE
from app.container import Container
from app.core.config import Settings
from app.llm.state_stores.memory import MemoryModelStateStore
from app.main import create_app
from app.schemas.chat import ChatEvent, ChatMessage, Mention
from app.schemas.repo import Repo, RepoSource, RepoSourceKind, RepoStatus
from app.usage.interfaces import UsageReport
from tests.unit.generation.fakes import FakeRepoFiles


class FakeDb:
    def __init__(self, reachable: bool = True) -> None:
        self.reachable = reachable

    async def ping(self) -> bool:
        return self.reachable


class FakeRepoRegistry:
    def __init__(self) -> None:
        self.repos: dict[UUID, Repo] = {}

    async def create(self, *, name: str, source: RepoSourceKind, url: str | None) -> Repo:
        now = datetime.now(UTC)
        repo = Repo(
            id=uuid4(),
            name=name,
            source=source,
            url=url,
            status="queued",
            progress=0,
            created_at=now,
            updated_at=now,
        )
        self.repos[repo.id] = repo
        return repo

    def add(self, status: RepoStatus) -> Repo:
        now = datetime.now(UTC)
        repo = Repo(
            id=uuid4(),
            name="o/r",
            source="github",
            status=status,
            progress=1 if status == "ready" else 0,
            created_at=now,
            updated_at=now,
        )
        self.repos[repo.id] = repo
        return repo

    async def get(self, repo_id: UUID) -> Repo | None:
        return self.repos.get(repo_id)

    async def list(self) -> list[Repo]:
        return list(self.repos.values())

    async def update(self, repo_id: UUID, **fields: Any) -> None:
        raise NotImplementedError

    async def delete(self, repo_id: UUID) -> bool:
        return self.repos.pop(repo_id, None) is not None


class FakeIngestService:
    def __init__(self, registry: FakeRepoRegistry | None = None) -> None:
        self.registry = registry or FakeRepoRegistry()
        self.started: list[tuple[UUID, RepoSource]] = []

    async def create_from_url(self, url: str) -> Repo:
        repo = await self.registry.create(
            name="/".join(url.split("/")[-2:]), source="github", url=url
        )
        await self.start(repo.id, RepoSource(kind="github", url=url))
        return repo

    async def create_from_upload(self, saved_zip: Path, name: str) -> Repo:
        repo = await self.registry.create(name=name, source="zip", url=None)
        zip_path = saved_zip.with_name(f"{repo.id}.zip")
        await asyncio.to_thread(saved_zip.replace, zip_path)
        await self.start(repo.id, RepoSource(kind="zip", zip_path=str(zip_path)))
        return repo

    async def start(self, repo_id: UUID, source: RepoSource) -> None:
        self.started.append((repo_id, source))

    async def delete(self, repo_id: UUID) -> bool:
        return await self.registry.delete(repo_id)


class FakePipeline:
    """Yields ``events``; if an item is an exception it is raised at that point."""

    def __init__(self, events: Sequence[ChatEvent | Exception]) -> None:
        self.events = events
        self.calls: list[tuple[UUID, list[ChatMessage], str]] = []
        self.mentions_seen: list[list[Mention]] = []

    async def run(
        self,
        repo_id: UUID,
        messages: Sequence[ChatMessage],
        request_id: str,
        mentions: Sequence[Mention] = (),
    ) -> AsyncGenerator[ChatEvent]:
        self.calls.append((repo_id, list(messages), request_id))
        self.mentions_seen.append(list(mentions))
        for event in self.events:
            if isinstance(event, Exception):
                raise event
            yield event


class FakeUsageStore:
    def __init__(self) -> None:
        self.queries: list[tuple[UUID | None, datetime | None]] = []

    def new_tracker(self, request_id: str, repo_id: UUID | None) -> Any:
        raise NotImplementedError

    async def report(self, repo_id: UUID | None, since: datetime | None) -> UsageReport:
        self.queries.append((repo_id, since))
        return UsageReport(
            requests=2,
            input_tokens=10,
            output_tokens=5,
            total_tokens=15,
            by_step={"answer": 15},
            by_model={"m": 15},
        )


class Fixture:
    def __init__(self, tmp_path: Path) -> None:
        self.settings = Settings(
            _env_file=None,  # type: ignore[call-arg]
            gemini_api_key="k",  # type: ignore[arg-type]
            repos_dir=str(tmp_path),
            max_repo_mb=1,
            max_messages=4,
            max_message_chars=50,
        )
        self.db = FakeDb()
        self.registry = FakeRepoRegistry()
        self.ingest = FakeIngestService(self.registry)
        self.pipeline = FakePipeline([])
        self.usage = FakeUsageStore()
        self.repo_files = FakeRepoFiles()
        self.state_store = MemoryModelStateStore()
        self.container = Container(self.settings, self.db)  # type: ignore[arg-type]
        self.container.with_overrides(
            repo_registry=self.registry,
            ingest_service=self.ingest,
            usage_store=self.usage,
            repo_files=self.repo_files,
            model_state_store=self.state_store,
        )
        self.app = create_app(self.settings, self.container)

    def use_pipeline(self, pipeline: FakePipeline) -> None:
        self.pipeline = pipeline
        self.container.with_overrides(chat_pipeline=pipeline)

    def client(self, *, csrf_header: bool = True) -> TestClient:
        headers = {CSRF_HEADER: CSRF_VALUE} if csrf_header else {}
        return TestClient(self.app, raise_server_exceptions=False, headers=headers)


@pytest.fixture
def fx(tmp_path: Path) -> Fixture:
    return Fixture(tmp_path)
