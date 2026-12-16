"""Composition root — the ONLY place that turns config names into concrete implementations.

Every part is a lazily built, cached property: ``settings.<part>`` names the implementation, the
part's registry imports ``app/<area>/<package>/<name>.py`` and calls its factory with this
container,
so a factory can ask for the other parts it needs
(``container.embedder`` ...).

Tests and alternative deployments override parts without touching code:
    container = Container(settings, db).with_overrides(
        embedder=FakeEmbedder(), answer_llm=FakeLLM()
    )
"""

from __future__ import annotations

from functools import cached_property
from typing import Any, Self

from app.core.config import Settings
from app.generation.interfaces import ChatPipeline, PromptSet, QueryRewriter, pipelines
from app.generation.interfaces import prompt_sets as prompt_set_registry
from app.generation.interfaces import rewriters as rewriter_registry
from app.guardrails.interfaces import InputGuard, OutputGuard
from app.guardrails.interfaces import input_guards as input_guard_registry
from app.guardrails.interfaces import output_guards as output_guard_registry
from app.ingestion.interfaces import (
    Chunker,
    FactExtractor,
    FileFilter,
    IngestService,
    JobRunner,
    SecretMasker,
    SourceFetcher,
    chunkers,
    fact_extractors,
    fetchers,
    file_filters,
    ingest_services,
    job_runners,
    secret_maskers,
)
from app.llm.interfaces import Balancer, LLMClient, ModelStateStore, balancers, state_stores
from app.retrieval.interfaces import (
    Embedder,
    Fusion,
    KeywordIndex,
    RepoFactsSource,
    Reranker,
    Retriever,
    VectorStore,
    embedders,
    fusions,
    keyword_indexes,
    repo_facts_sources,
    rerankers,
    retrievers,
    vector_stores,
)
from app.storage.db import Database
from app.storage.interfaces import RepoFiles, RepoRegistry, repo_files, repo_registries
from app.usage.interfaces import UsageStore, usage_stores


class Container:
    def __init__(self, settings: Settings, db: Database) -> None:
        self.settings = settings
        self.db = db

    def with_overrides(self, **parts: Any) -> Self:
        """Pre-seed cached parts (e.g. fakes in tests). Unknown names raise."""
        for name, value in parts.items():
            if not isinstance(getattr(type(self), name, None), cached_property):
                raise AttributeError(f"Container has no part named {name!r}")
            self.__dict__[name] = value
        return self

    # ---- storage ----
    @cached_property
    def repo_registry(self) -> RepoRegistry:
        return repo_registries.build(self.settings.repo_registry, self)

    @cached_property
    def repo_files(self) -> RepoFiles:
        return repo_files.build(self.settings.repo_files, self)

    # ---- ingestion ----
    @cached_property
    def github_fetcher(self) -> SourceFetcher:
        return fetchers.build("github", self)

    @cached_property
    def zip_fetcher(self) -> SourceFetcher:
        return fetchers.build("zip", self)

    @cached_property
    def file_filter(self) -> FileFilter:
        return file_filters.build(self.settings.file_filter, self)

    @cached_property
    def chunker(self) -> Chunker:
        return chunkers.build(self.settings.chunker, self)

    @cached_property
    def fact_extractors(self) -> list[FactExtractor]:
        return [fact_extractors.build(name, self) for name in self.settings.fact_extractors]

    @cached_property
    def secret_masker(self) -> SecretMasker:
        return secret_maskers.build(self.settings.secret_masker, self)

    @cached_property
    def job_runner(self) -> JobRunner:
        return job_runners.build(self.settings.job_runner, self)

    @cached_property
    def ingest_service(self) -> IngestService:
        return ingest_services.build(self.settings.ingest_service, self)

    # ---- retrieval ----
    @cached_property
    def embedder(self) -> Embedder:
        return embedders.build(self.settings.embedder, self)

    @cached_property
    def vector_store(self) -> VectorStore:
        return vector_stores.build(self.settings.vector_store, self)

    @cached_property
    def keyword_index(self) -> KeywordIndex:
        return keyword_indexes.build(self.settings.keyword_index, self)

    @cached_property
    def fusion(self) -> Fusion:
        return fusions.build(self.settings.fusion, self)

    @cached_property
    def repo_facts(self) -> RepoFactsSource:
        return repo_facts_sources.build(self.settings.repo_facts_source, self)

    @cached_property
    def reranker(self) -> Reranker:
        return rerankers.build(self.settings.reranker, self)

    @cached_property
    def retriever(self) -> Retriever:
        return retrievers.build(self.settings.retriever, self)

    # ---- LLM pool ----
    @cached_property
    def model_state_store(self) -> ModelStateStore:
        return state_stores.build(self.settings.model_state_store, self)

    @cached_property
    def balancer(self) -> Balancer:
        return balancers.build(self.settings.llm_balancer, self)

    @cached_property
    def answer_llm(self) -> LLMClient:
        from app.llm.router import ModelRouter

        return ModelRouter.from_container(self, self.settings.llm_models)

    @cached_property
    def rewrite_llm(self) -> LLMClient:
        from app.llm.router import ModelRouter

        return ModelRouter.from_container(self, self.settings.rewrite_models)

    # ---- generation & guardrails ----
    @cached_property
    def prompt_set(self) -> PromptSet:
        return prompt_set_registry.build(self.settings.prompt_version, self)

    @cached_property
    def query_rewriter(self) -> QueryRewriter:
        return rewriter_registry.build(self.settings.query_rewriter, self)

    @cached_property
    def input_guards(self) -> list[InputGuard]:
        return [input_guard_registry.build(n, self) for n in self.settings.input_guards]

    @cached_property
    def output_guards(self) -> list[OutputGuard]:
        return [output_guard_registry.build(n, self) for n in self.settings.output_guards]

    @cached_property
    def chat_pipeline(self) -> ChatPipeline:
        return pipelines.build(self.settings.chat_pipeline, self)

    # ---- usage ----
    @cached_property
    def usage_store(self) -> UsageStore:
        return usage_stores.build(self.settings.usage_store, self)
