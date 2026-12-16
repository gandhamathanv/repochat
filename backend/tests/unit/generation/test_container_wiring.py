"""Plug-and-play acceptance: the default retrieval/generation/guardrail/usage parts are built
from config by the registries, and a container with fake I/O parts runs the full chat flow."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.container import Container
from app.core.config import Settings
from app.schemas.chat import ChatMessage, DoneEvent, SourcesEvent
from app.schemas.repo import Repo
from app.storage.db import Database
from tests.unit.generation.fakes import (
    FakeEmbedder,
    FakeKeywordIndex,
    FakeLLM,
    FakeRepoFacts,
    FakeVectorStore,
    make_chunk,
    scored,
)

REPO_ID = uuid4()


class FakeRepoRegistry:
    async def get(self, repo_id: UUID) -> Repo:
        now = datetime.now(UTC)
        return Repo(
            id=repo_id,
            name="o/r",
            source="zip",
            status="ready",
            progress=1,
            created_at=now,
            updated_at=now,
        )


async def test_container_builds_default_chat_pipeline_from_registries(settings: Settings) -> None:
    settings = settings.model_copy(update={"usage_store": "memory"})
    chunk = make_chunk(REPO_ID, path="app/main.py")
    container = Container(settings, Database("postgresql://unused/unused")).with_overrides(
        embedder=FakeEmbedder(),
        vector_store=FakeVectorStore([scored(chunk)]),
        keyword_index=FakeKeywordIndex([]),
        repo_registry=FakeRepoRegistry(),
        answer_llm=FakeLLM(["It returns 1 [1]"]),
        rewrite_llm=FakeLLM(["unused"]),
    )
    messages = [ChatMessage(role="user", content="How does main work?")]
    events = [e async for e in container.chat_pipeline.run(REPO_ID, messages, "req")]
    assert [e.type for e in events] == ["sources", "token", "usage", "done"]
    assert isinstance(events[0], SourcesEvent) and events[0].sources[0].url is None
    assert isinstance(events[-1], DoneEvent) and not events[-1].refused
    assert container.prompt_set.version == "v1"


def test_container_builds_default_repo_facts_source_from_registry(settings: Settings) -> None:
    from app.retrieval.repo_facts_sources.postgres import PostgresRepoFacts

    container = Container(settings, Database("postgresql://unused/unused"))
    assert isinstance(container.repo_facts, PostgresRepoFacts)


def test_container_builds_default_repo_files_from_registry(settings: Settings) -> None:
    from app.storage.repo_files.postgres import PostgresRepoFiles

    container = Container(settings, Database("postgresql://unused/unused"))
    assert isinstance(container.repo_files, PostgresRepoFiles)


async def test_hybrid_retriever_uses_the_container_repo_facts_part(settings: Settings) -> None:
    facts = FakeRepoFacts([scored(make_chunk(REPO_ID, path="pyproject.toml", kind="repo_fact"))])
    container = Container(settings, Database("postgresql://unused/unused")).with_overrides(
        embedder=FakeEmbedder(),
        vector_store=FakeVectorStore([]),
        keyword_index=FakeKeywordIndex([]),
        repo_facts=facts,
    )
    result = await container.retriever.retrieve(REPO_ID, "what dependencies", 3, "dependencies")
    assert [r.chunk.path for r in result] == ["pyproject.toml"]
    assert facts.calls == ["dependencies"]
