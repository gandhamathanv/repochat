"""Ingest pipeline: fetch → filter → mask secrets → chunk + extract facts → embed → store.

Runs as a background job; status and progress are written to the RepoRegistry so the UI can
poll them. Progress: 0 → 0.1 fetched → up to 0.5 parsed → up to 0.95 embedded → 1 ready.
CPU-bound and blocking work runs in worker threads so the API stays responsive.

Secrets are masked in the worker thread over each whole file BEFORE chunking, so a private key
can never be split across chunks. The checkout and uploaded zip are deleted when the job ends
(success, failure or cancellation): snippets are served from ``chunks.content`` and whole
files from ``file_contents`` (masked text, written with the chunks). At most
``max_concurrent_ingests`` jobs run at once; the rest stay ``queued``. Fact chunks win over
ordinary chunks with the same path and line range (the README would
otherwise be indexed twice)."""

from __future__ import annotations

import asyncio
import logging
import shutil
import time
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from app.core.errors import IngestError
from app.ingestion.interfaces import IngestService, SourceFetcher, SourceFile, ingest_services
from app.ingestion.services.cleanup import delete_repo, ingest_job_name, remove_repo_files
from app.retrieval.interfaces import Vector
from app.schemas.chunk import Chunk, ChunkDraft
from app.schemas.repo import FileContent, Repo, RepoSource

if TYPE_CHECKING:
    from app.container import Container

logger = logging.getLogger(__name__)

PROGRESS_FETCHED = 0.1
PROGRESS_PARSED = 0.5
PROGRESS_EMBEDDED = 0.95
FILES_PER_PROGRESS_STEP = 100
GENERIC_FAILURE = "Ingestion failed unexpectedly. Please try again."


def drop_duplicates(chunks: Sequence[ChunkDraft], facts: Sequence[ChunkDraft]) -> list[ChunkDraft]:
    """Facts first; an ordinary chunk with the same (path, start, end) as a fact is dropped."""
    taken = {(f.path, f.start_line, f.end_line) for f in facts}
    return [*facts, *(c for c in chunks if (c.path, c.start_line, c.end_line) not in taken)]


def count_lines(text: str) -> int:
    """Lines as an editor numbers them: a trailing newline does not start another line."""
    return text.count("\n") + (0 if not text or text.endswith("\n") else 1)


class PipelineIngestService:
    def __init__(self, container: Container) -> None:
        self._container = container
        self._slots = asyncio.Semaphore(container.settings.max_concurrent_ingests)

    async def create_from_url(self, url: str) -> Repo:
        name = "/".join(url.split("/")[-2:])
        repo = await self._container.repo_registry.create(name=name, source="github", url=url)
        await self.start(repo.id, RepoSource(kind="github", url=url))
        return repo

    async def create_from_upload(self, saved_zip: Path, name: str) -> Repo:
        try:
            repo = await self._container.repo_registry.create(name=name, source="zip", url=None)
            zip_path = saved_zip.with_name(f"{repo.id}.zip")
            await asyncio.to_thread(saved_zip.replace, zip_path)
        except BaseException:
            await asyncio.to_thread(saved_zip.unlink, missing_ok=True)
            raise
        await self.start(repo.id, RepoSource(kind="zip", zip_path=str(zip_path)))
        return repo

    async def start(self, repo_id: UUID, source: RepoSource) -> None:
        self._container.job_runner.submit(
            ingest_job_name(repo_id), lambda: self.run(repo_id, source)
        )

    async def delete(self, repo_id: UUID) -> bool:
        return await delete_repo(self._container, repo_id)

    async def run(self, repo_id: UUID, source: RepoSource) -> None:
        """Ingest and record the outcome on the repo row. Never raises for ingest failures.

        Cancellation (repo deleted mid-ingest) propagates without marking the row failed."""
        registry = self._container.repo_registry
        try:
            async with self._slots:
                await self._ingest(repo_id, source)
        except IngestError as exc:
            logger.warning("ingest failed", extra={"repo_id": str(repo_id), "error": exc.message})
            await registry.update(repo_id, status="failed", error=exc.message)
        except Exception:
            logger.exception("ingest crashed", extra={"repo_id": str(repo_id)})
            await registry.update(repo_id, status="failed", error=GENERIC_FAILURE)
        finally:
            await asyncio.to_thread(remove_repo_files, self._container.settings.repos_dir, repo_id)

    def _fetcher(self, source: RepoSource) -> SourceFetcher:
        if source.kind == "github":
            return self._container.github_fetcher
        return self._container.zip_fetcher

    async def _ingest(self, repo_id: UUID, source: RepoSource) -> None:
        c = self._container
        registry = c.repo_registry
        log = {"repo_id": str(repo_id), "source_kind": source.kind}
        timings: dict[str, float] = {}

        started = time.perf_counter()
        await registry.update(repo_id, status="fetching", progress=0.0)
        dest = Path(c.settings.repos_dir) / str(repo_id) / "src"
        await asyncio.to_thread(shutil.rmtree, dest, True)
        await asyncio.to_thread(dest.parent.mkdir, parents=True, exist_ok=True)
        fetched = await self._fetcher(source).fetch(source, dest)
        timings["fetch_ms"] = _ms_since(started)
        await registry.update(
            repo_id, status="parsing", progress=PROGRESS_FETCHED, commit_sha=fetched.commit_sha
        )

        started = time.perf_counter()
        files = await asyncio.to_thread(c.file_filter, fetched.root)
        if not files:
            raise IngestError("No indexable source files were found in the repository.")
        drafts, contents = await self._chunk_files(repo_id, files)
        facts = await asyncio.to_thread(self._extract_facts, fetched.root, files)
        drafts = drop_duplicates(drafts, facts)
        timings["parse_ms"] = _ms_since(started)
        await registry.update(repo_id, status="embedding", progress=PROGRESS_PARSED)

        started = time.perf_counter()
        vectors = await self._embed(repo_id, drafts)
        timings["embed_ms"] = _ms_since(started)

        started = time.perf_counter()
        chunks = [
            Chunk(id=uuid4(), repo_id=repo_id, commit_sha=fetched.commit_sha, **d.model_dump())
            for d in drafts
        ]
        await c.vector_store.replace(repo_id, chunks, vectors)
        await c.keyword_index.index(repo_id, chunks)
        await c.repo_files.replace_contents(repo_id, contents)
        timings["store_ms"] = _ms_since(started)

        await registry.update(
            repo_id,
            status="ready",
            progress=1.0,
            file_count=len(files),
            chunk_count=len(chunks),
        )
        logger.info(
            "ingest complete",
            extra={
                **log,
                **timings,
                "file_count": len(files),
                "chunk_count": len(chunks),
                "fact_count": len(facts),
                "commit_sha": fetched.commit_sha,
            },
        )

    async def _chunk_files(
        self, repo_id: UUID, files: Sequence[SourceFile]
    ) -> tuple[list[ChunkDraft], list[FileContent]]:
        drafts: list[ChunkDraft] = []
        contents: list[FileContent] = []
        span = PROGRESS_PARSED - PROGRESS_FETCHED
        for index in range(0, len(files), FILES_PER_PROGRESS_STEP):
            batch = files[index : index + FILES_PER_PROGRESS_STEP]
            batch_drafts, batch_contents = await asyncio.to_thread(self._chunk_batch, batch)
            drafts.extend(batch_drafts)
            contents.extend(batch_contents)
            done = min(len(files), index + FILES_PER_PROGRESS_STEP)
            await self._container.repo_registry.update(
                repo_id, progress=PROGRESS_FETCHED + span * done / len(files)
            )
        return drafts, contents

    def _chunk_batch(
        self, files: Sequence[SourceFile]
    ) -> tuple[list[ChunkDraft], list[FileContent]]:
        """Chunk each file and keep its masked whole text (never the raw one) for the viewer."""
        chunker = self._container.chunker
        drafts: list[ChunkDraft] = []
        contents: list[FileContent] = []
        for file in files:
            text = file.abs_path.read_text(encoding="utf-8", errors="replace")
            masked = self._mask(file.path, text)
            drafts.extend(chunker(file, masked))
            contents.append(
                FileContent(
                    path=file.path,
                    language=file.language,
                    line_count=count_lines(masked),
                    content=masked,
                )
            )
        return drafts, contents

    def _mask(self, path: str, text: str) -> str:
        masked = self._container.secret_masker(text)
        if masked.count("\n") != text.count("\n"):
            raise RuntimeError(f"secret masker changed the line count of {path}")
        return masked

    def _extract_facts(self, root: Path, files: Sequence[SourceFile]) -> list[ChunkDraft]:
        """Facts are an enrichment: a failing extractor is logged with its stack and skipped."""
        facts: list[ChunkDraft] = []
        for extractor in self._container.fact_extractors:
            try:
                facts.extend(
                    d.model_copy(update={"content": self._mask(d.path, d.content)})
                    for d in extractor(root, files)
                )
            except Exception:
                logger.exception(
                    "fact extractor failed; skipped", extra={"extractor": repr(extractor)}
                )
        return facts

    async def _embed(self, repo_id: UUID, drafts: Sequence[ChunkDraft]) -> list[Vector]:
        embedder = self._container.embedder
        batch_size = self._container.settings.embedding_batch_size
        span = PROGRESS_EMBEDDED - PROGRESS_PARSED
        vectors: list[Vector] = []
        for index in range(0, len(drafts), batch_size):
            texts = [d.content for d in drafts[index : index + batch_size]]
            batch = await asyncio.to_thread(embedder.embed_documents, texts)
            if len(batch) != len(texts):
                raise RuntimeError(f"embedder returned {len(batch)} vectors for {len(texts)} texts")
            vectors.extend(batch)
            await self._container.repo_registry.update(
                repo_id, progress=PROGRESS_PARSED + span * len(vectors) / len(drafts)
            )
        return vectors


def _ms_since(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 1)


@ingest_services.register("pipeline")
def build(container: Container) -> IngestService:
    return PipelineIngestService(container)
