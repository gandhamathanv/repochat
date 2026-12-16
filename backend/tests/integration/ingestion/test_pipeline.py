"""End-to-end ingest with real fetcher/filter/chunker/extractors/masker and faked storage."""

import asyncio
import zipfile
from pathlib import Path
from uuid import UUID

import pytest

from app.container import Container
from app.core.config import Settings
from app.core.errors import IngestError
from app.ingestion.interfaces import FetchedRepo
from app.ingestion.job_runners.inprocess import InProcessJobRunner
from app.ingestion.services.pipeline import count_lines
from app.schemas.repo import RepoSource
from app.storage.db import Database
from tests.integration.ingestion.conftest import (
    FakeEmbedder,
    FakeKeywordIndex,
    FakeRegistry,
    FakeVectorStore,
)
from tests.unit.generation.fakes import FakeRepoFiles

AWS_KEY = "AKIA" + "ABCDEFGHIJKLMNOP"
REPO_FILES = {
    "demo-main/README.md": "# Demo\nA tiny demo service.\n",
    "demo-main/app/main.py": (
        "from fastapi import FastAPI\n\napp = FastAPI()\n\n\n"
        '@app.get("/items")\ndef list_items():\n    return []\n'
    ),
    "demo-main/app/settings.py": f'AWS_ACCESS_KEY_ID = "{AWS_KEY}"\n',
    "demo-main/requirements.txt": "fastapi==0.1\n",
    "demo-main/web/app.ts": "export function hello(): string {\n  return 'hi';\n}\n",
    "demo-main/.env": "SECRET=1\n",
}


def make_zip(path: Path, entries: dict[str, str]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return path


def write_checkout(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "main.py").write_text("def main():\n    return 1\n")


class Harness:
    def __init__(self, settings: Settings) -> None:
        self.registry = FakeRegistry()
        self.embedder = FakeEmbedder()
        self.vectors = FakeVectorStore()
        self.keywords = FakeKeywordIndex()
        self.runner = InProcessJobRunner()
        self.files = FakeRepoFiles()
        self.container = Container(settings, Database("postgresql://unused")).with_overrides(
            repo_registry=self.registry,
            embedder=self.embedder,
            vector_store=self.vectors,
            keyword_index=self.keywords,
            repo_files=self.files,
            job_runner=self.runner,
        )

    async def ingest(self, source: RepoSource) -> UUID:
        repo = await self.registry.create(name="demo", source=source.kind, url=source.url)
        await self.container.ingest_service.start(repo.id, source)
        await self.runner.join()
        return repo.id

    def progress(self) -> list[float]:
        return [u["progress"] for u in self.registry.updates if "progress" in u]

    def statuses(self) -> list[str]:
        return [u["status"] for u in self.registry.updates if "status" in u]


@pytest.fixture
def harness(ingest_settings: Settings) -> Harness:
    return Harness(ingest_settings)


async def test_zip_ingest_reaches_ready_with_chunks_and_facts(
    harness: Harness, tmp_path: Path
) -> None:
    archive = make_zip(tmp_path / "demo.zip", REPO_FILES)
    repo_id = await harness.ingest(RepoSource(kind="zip", zip_path=str(archive)))

    repo = harness.registry.repos[repo_id]
    assert (repo.status, repo.progress, repo.error) == ("ready", 1.0, None)
    assert harness.statuses() == ["fetching", "parsing", "embedding", "ready"]
    assert harness.progress() == sorted(harness.progress())
    chunks, vectors = harness.vectors.stored[repo_id]
    assert len(chunks) == len(vectors) == repo.chunk_count
    assert repo.file_count == 5
    assert harness.keywords.indexed[repo_id] == len(chunks)
    assert max(harness.embedder.calls) <= 3
    assert {c.repo_id for c in chunks} == {repo_id}
    assert len({c.id for c in chunks}) == len(chunks)


async def test_ingest_produces_symbols_facts_and_masks_secrets(
    harness: Harness, tmp_path: Path
) -> None:
    archive = make_zip(tmp_path / "demo.zip", REPO_FILES)
    repo_id = await harness.ingest(RepoSource(kind="zip", zip_path=str(archive)))
    chunks, _ = harness.vectors.stored[repo_id]

    symbols = {(c.path, c.symbol) for c in chunks if c.kind == "code"}
    assert ("app/main.py", "list_items") in symbols
    assert ("web/app.ts", "hello") in symbols
    facts = {c.symbol for c in chunks if c.kind == "repo_fact"}
    assert {"api endpoints", "dependencies (requirements.txt)", "file tree", "Demo"} <= facts
    assert not any(c.path == ".env" for c in chunks)
    assert all(AWS_KEY not in c.content for c in chunks)
    readme = [c for c in chunks if c.path == "README.md"]
    assert [c.kind for c in readme] == ["repo_fact"]
    assert not (Path(harness.container.settings.repos_dir) / str(repo_id)).exists()


async def test_github_source_uses_github_fetcher_and_records_commit(
    harness: Harness, tmp_path: Path
) -> None:
    class FakeGitHubFetcher:
        async def fetch(self, source: RepoSource, dest: Path) -> FetchedRepo:
            write_checkout(dest)
            return FetchedRepo(dest, "o/r", commit_sha="abc123", url=source.url)

    harness.container.with_overrides(github_fetcher=FakeGitHubFetcher())
    repo_id = await harness.ingest(RepoSource(kind="github", url="https://github.com/o/r"))
    repo = harness.registry.repos[repo_id]
    assert (repo.status, repo.commit_sha) == ("ready", "abc123")
    chunks, _ = harness.vectors.stored[repo_id]
    assert {c.commit_sha for c in chunks} == {"abc123"}


async def test_ingest_error_marks_repo_failed_with_its_message(
    harness: Harness, tmp_path: Path
) -> None:
    archive = make_zip(tmp_path / "empty.zip", {"only/.env": "X=1\n", "only/logo.png": "\0\0"})
    repo_id = await harness.ingest(RepoSource(kind="zip", zip_path=str(archive)))
    repo = harness.registry.repos[repo_id]
    assert repo.status == "failed"
    assert repo.error == "No indexable source files were found in the repository."
    assert repo_id not in harness.vectors.stored


async def test_fetch_error_message_is_shown(harness: Harness, tmp_path: Path) -> None:
    class FailingFetcher:
        async def fetch(self, source: RepoSource, dest: Path) -> FetchedRepo:
            raise IngestError("Repository not found or it is private.")

    harness.container.with_overrides(github_fetcher=FailingFetcher())
    repo_id = await harness.ingest(RepoSource(kind="github", url="https://github.com/o/r"))
    repo = harness.registry.repos[repo_id]
    assert (repo.status, repo.error) == ("failed", "Repository not found or it is private.")


async def test_unexpected_error_marks_failed_with_generic_message(
    harness: Harness, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    harness.vectors.fail = True
    archive = make_zip(tmp_path / "demo.zip", REPO_FILES)
    repo_id = await harness.ingest(RepoSource(kind="zip", zip_path=str(archive)))
    repo = harness.registry.repos[repo_id]
    assert repo.status == "failed"
    assert repo.error == "Ingestion failed unexpectedly. Please try again."
    assert "database exploded" not in (repo.error or "")
    assert any(r.getMessage() == "ingest crashed" and r.exc_info for r in caplog.records)


async def test_container_builds_every_ingestion_part_from_config(harness: Harness) -> None:
    c = harness.container
    parts = [c.github_fetcher, c.zip_fetcher, c.file_filter, c.chunker, c.secret_masker]
    assert all(part is not None for part in parts)
    assert len(c.fact_extractors) == len(c.settings.fact_extractors)


KEY_LINE = "MIIEpAIBAAKCAQEA" + "x" * 48


async def test_private_key_straddling_a_chunk_window_leaks_no_key_lines(
    harness: Harness, tmp_path: Path
) -> None:
    pem = [
        "-----BEGIN RSA PRIVATE KEY-----",
        *[KEY_LINE] * 28,
        "-----END RSA PRIVATE KEY-----",
    ]
    filler = [f"filler line {i}" for i in range(100)]
    text = "\n".join([*filler, *pem]) + "\n"
    archive = make_zip(tmp_path / "k.zip", {"proj/certs/key.txt": text, "proj/a.py": "x = 1\n"})
    repo_id = await harness.ingest(RepoSource(kind="zip", zip_path=str(archive)))

    chunks, _ = harness.vectors.stored[repo_id]
    key_chunks = [c for c in chunks if c.path == "certs/key.txt"]
    assert len(key_chunks) > 1
    assert all("MIIEpAIBAAKCAQEA" not in c.content for c in key_chunks)
    assert any("filler line 99" in c.content for c in key_chunks)
    assert max(c.end_line for c in key_chunks) == len(filler) + len(pem)


async def test_fact_chunks_are_masked_too(harness: Harness, tmp_path: Path) -> None:
    readme = f"# Demo\nexport AWS={AWS_KEY}\n"
    archive = make_zip(tmp_path / "f.zip", {"d/README.md": readme, "d/a.py": "x = 1\n"})
    repo_id = await harness.ingest(RepoSource(kind="zip", zip_path=str(archive)))
    chunks, _ = harness.vectors.stored[repo_id]
    assert all(AWS_KEY not in c.content for c in chunks)


def repo_paths(harness: Harness, repo_id: UUID) -> tuple[Path, Path]:
    base = Path(harness.container.settings.repos_dir)
    return base / str(repo_id), base / "uploads" / f"{repo_id}.zip"


async def test_checkout_and_upload_are_removed_after_success(
    harness: Harness, tmp_path: Path
) -> None:
    base = Path(harness.container.settings.repos_dir)
    (base / "uploads").mkdir(parents=True)
    archive = make_zip(base / "uploads" / "pending.zip", REPO_FILES)
    repo = await harness.registry.create(name="demo", source="zip", url=None)
    upload = archive.rename(base / "uploads" / f"{repo.id}.zip")
    await harness.container.ingest_service.start(
        repo.id, RepoSource(kind="zip", zip_path=str(upload))
    )
    await harness.runner.join()
    assert harness.registry.repos[repo.id].status == "ready"
    assert repo_paths(harness, repo.id) == (base / str(repo.id), upload)
    assert not any(path.exists() for path in repo_paths(harness, repo.id))


async def test_checkout_and_upload_are_removed_after_failure(harness: Harness) -> None:
    base = Path(harness.container.settings.repos_dir)
    (base / "uploads").mkdir(parents=True)
    repo = await harness.registry.create(name="demo", source="zip", url=None)
    upload = make_zip(base / "uploads" / f"{repo.id}.zip", {"o/.env": "X=1\n"})
    await harness.container.ingest_service.start(
        repo.id, RepoSource(kind="zip", zip_path=str(upload))
    )
    await harness.runner.join()
    assert harness.registry.repos[repo.id].status == "failed"
    assert not any(path.exists() for path in repo_paths(harness, repo.id))


class GatedFetcher:
    """Blocks inside ``fetch`` until released, so tests can observe a running ingest."""

    def __init__(self) -> None:
        self.started: list[str] = []
        self.release = asyncio.Event()
        self.entered = asyncio.Event()

    async def fetch(self, source: RepoSource, dest: Path) -> FetchedRepo:
        self.started.append(source.url or "")
        self.entered.set()
        write_checkout(dest)
        await self.release.wait()
        return FetchedRepo(dest, "o/r", commit_sha="abc", url=source.url)


async def test_second_ingest_waits_queued_until_the_first_finishes(harness: Harness) -> None:
    fetcher = GatedFetcher()
    harness.container.with_overrides(github_fetcher=fetcher)
    first = await harness.registry.create(name="a", source="github", url="https://github.com/o/a")
    second = await harness.registry.create(name="b", source="github", url="https://github.com/o/b")
    service = harness.container.ingest_service
    await service.start(first.id, RepoSource(kind="github", url="https://github.com/o/a"))
    await service.start(second.id, RepoSource(kind="github", url="https://github.com/o/b"))

    await fetcher.entered.wait()
    for _ in range(5):
        await asyncio.sleep(0)
    assert fetcher.started == ["https://github.com/o/a"]
    assert harness.registry.repos[first.id].status == "fetching"
    assert harness.registry.repos[second.id].status == "queued"

    fetcher.release.set()
    await harness.runner.join()
    assert fetcher.started == ["https://github.com/o/a", "https://github.com/o/b"]
    assert {harness.registry.repos[i].status for i in (first.id, second.id)} == {"ready"}


async def test_delete_during_ingest_cancels_job_removes_files_and_never_marks_failed(
    harness: Harness,
) -> None:
    fetcher = GatedFetcher()
    harness.container.with_overrides(github_fetcher=fetcher)
    repo = await harness.registry.create(name="a", source="github", url="https://github.com/o/a")
    await harness.container.ingest_service.start(
        repo.id, RepoSource(kind="github", url="https://github.com/o/a")
    )
    await fetcher.entered.wait()
    assert repo_paths(harness, repo.id)[0].exists()

    assert await harness.container.ingest_service.delete(repo.id) is True

    assert harness.runner.active == 0
    assert repo.id not in harness.registry.repos
    assert not any(path.exists() for path in repo_paths(harness, repo.id))
    assert "failed" not in harness.statuses()
    assert repo.id not in harness.vectors.stored


async def test_delete_of_unknown_repo_reports_false(harness: Harness) -> None:
    assert await harness.container.ingest_service.delete(UUID(int=1)) is False


async def test_ingest_stores_masked_whole_files_for_the_viewer(
    harness: Harness, tmp_path: Path
) -> None:
    archive = make_zip(tmp_path / "demo.zip", REPO_FILES)
    repo_id = await harness.ingest(RepoSource(kind="zip", zip_path=str(archive)))

    stored = harness.files.contents[repo_id]
    assert set(stored) == {
        "README.md",
        "app/main.py",
        "app/settings.py",
        "requirements.txt",
        "web/app.ts",
    }
    settings = stored["app/settings.py"]
    assert AWS_KEY not in settings.content
    assert settings.content.startswith("AWS_ACCESS_KEY_ID = ")
    assert (settings.language, settings.line_count) == ("python", 1)
    main = stored["app/main.py"]
    assert main.content == REPO_FILES["demo-main/app/main.py"]
    assert (main.language, main.line_count) == ("python", 8)
    assert main.url is None


async def test_reingest_replaces_stored_files(harness: Harness, tmp_path: Path) -> None:
    first = make_zip(tmp_path / "a.zip", {"d/old.py": "x = 1\n", "d/keep.py": "y = 1\n"})
    repo_id = await harness.ingest(RepoSource(kind="zip", zip_path=str(first)))
    assert set(harness.files.contents[repo_id]) == {"old.py", "keep.py"}

    second = make_zip(tmp_path / "b.zip", {"d/new.py": "z = 1\n", "d/keep.py": "y = 2\n"})
    await harness.container.ingest_service.start(
        repo_id, RepoSource(kind="zip", zip_path=str(second))
    )
    await harness.runner.join()

    stored = harness.files.contents[repo_id]
    assert set(stored) == {"new.py", "keep.py"}
    assert stored["keep.py"].content == "y = 2\n"


def test_count_lines_ignores_trailing_newline() -> None:
    assert [count_lines(t) for t in ("", "a", "a\n", "a\nb", "a\n\n")] == [0, 1, 1, 2, 2]
