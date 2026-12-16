"""No network: the git subprocess is replaced by a scripted fake."""

import asyncio
from pathlib import Path
from typing import Any

import pytest

from app.core.errors import IngestError
from app.ingestion.fetchers.github import GitHubFetcher, parse_github_url
from app.schemas.repo import RepoSource


@pytest.mark.parametrize(
    ("url", "name"),
    [
        ("https://github.com/owner/repo", "owner/repo"),
        ("https://github.com/owner/repo.git", "owner/repo"),
        ("https://github.com/o-1/r.js/", "o-1/r.js"),
    ],
)
def test_parse_github_url_accepts_repo_urls(url: str, name: str) -> None:
    assert parse_github_url(url) == (f"https://github.com/{name}", name)


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/o/r",
        "https://gitlab.com/o/r",
        "https://github.com/o",
        "https://github.com/o/r/tree/main",
        "https://github.com/../r",
        "file:///etc",
        "https://github.com/o/r --upload-pack=x",
        "",
    ],
)
def test_parse_github_url_rejects_everything_else(url: str) -> None:
    with pytest.raises(IngestError):
        parse_github_url(url)


class FakeProcess:
    def __init__(
        self, returncode: int, stdout: bytes = b"", stderr: bytes = b"", hang: bool = False
    ):
        self.returncode: int | None = None
        self._result = (returncode, stdout, stderr)
        self._hang = hang
        self.killed = False

    async def communicate(self) -> tuple[bytes, bytes]:
        if self._hang:
            await asyncio.Event().wait()
        self.returncode = self._result[0]
        return self._result[1], self._result[2]

    def kill(self) -> None:
        self.killed = True

    async def wait(self) -> int:
        self.returncode = -9
        return -9


class FakeGit:
    def __init__(self, *processes: FakeProcess, files: dict[str, int] | None = None) -> None:
        self.processes = list(processes)
        self.calls: list[tuple[str, ...]] = []
        self.envs: list[dict[str, str]] = []
        self.files = files or {"app.py": 10}

    def checkout(self, dest: Path) -> None:
        dest.mkdir(parents=True, exist_ok=True)
        for name, size in self.files.items():
            (dest / name).write_bytes(b"x" * size)

    async def __call__(self, *args: str, **kwargs: Any) -> FakeProcess:
        self.calls.append(args)
        self.envs.append(kwargs["env"])
        if "clone" in args:
            self.checkout(Path(args[-1]))
        return self.processes.pop(0)


@pytest.fixture
def fake_git(monkeypatch: pytest.MonkeyPatch) -> Any:
    def install(*processes: FakeProcess, files: dict[str, int] | None = None) -> FakeGit:
        fake = FakeGit(*processes, files=files)
        monkeypatch.setattr(asyncio, "create_subprocess_exec", fake)
        return fake

    return install


def source(url: str = "https://github.com/owner/repo") -> RepoSource:
    return RepoSource(kind="github", url=url)


async def test_fetch_clones_shallow_safely_and_reads_commit(tmp_path: Path, fake_git: Any) -> None:
    git = fake_git(FakeProcess(0), FakeProcess(0, stdout=b"abc123\n"))
    repo = await GitHubFetcher(timeout_seconds=5, max_repo_mb=1, max_file_kb=500).fetch(
        source(), tmp_path / "src"
    )
    assert (repo.name, repo.commit_sha, repo.url) == (
        "owner/repo",
        "abc123",
        "https://github.com/owner/repo",
    )
    clone = git.calls[0]
    for flag in [
        "--depth",
        "--no-tags",
        "--single-branch",
        "--no-recurse-submodules",
        "--filter=blob:limit=500k",
        "core.hooksPath=/dev/null",
    ]:
        assert flag in clone
    assert clone[-3:] == ("--", "https://github.com/owner/repo", str(tmp_path / "src"))
    assert git.envs[0]["GIT_TERMINAL_PROMPT"] == "0"


async def test_fetch_revalidates_url(tmp_path: Path, fake_git: Any) -> None:
    git = fake_git()
    with pytest.raises(IngestError, match="Only public"):
        await GitHubFetcher(timeout_seconds=5, max_repo_mb=1, max_file_kb=500).fetch(
            source("https://evil.example/o/r"), tmp_path
        )
    assert git.calls == []


async def test_fetch_private_or_missing_repo_has_friendly_message(
    tmp_path: Path, fake_git: Any
) -> None:
    fake_git(FakeProcess(128, stderr=b"fatal: could not read Username for 'https://github.com'"))
    with pytest.raises(IngestError, match="not found or it is private"):
        await GitHubFetcher(timeout_seconds=5, max_repo_mb=1, max_file_kb=500).fetch(
            source(), tmp_path / "src"
        )


async def test_fetch_timeout_kills_git(tmp_path: Path, fake_git: Any) -> None:
    process = FakeProcess(0, hang=True)
    fake_git(process)
    with pytest.raises(IngestError, match="timed out"):
        await GitHubFetcher(timeout_seconds=0.01, max_repo_mb=1, max_file_kb=500).fetch(
            source(), tmp_path / "src"
        )
    assert process.killed


async def test_cancelled_fetch_kills_git_and_removes_checkout(
    tmp_path: Path, fake_git: Any
) -> None:
    process = FakeProcess(0, hang=True)
    fake_git(process)
    fetcher = GitHubFetcher(timeout_seconds=60, max_repo_mb=1, max_file_kb=500)
    task = asyncio.create_task(fetcher.fetch(source(), tmp_path / "src"))
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert process.killed
    assert not (tmp_path / "src").exists()


async def test_fetch_rejects_checkout_over_size_limit(tmp_path: Path, fake_git: Any) -> None:
    fake_git(FakeProcess(0), files={"big.bin": 1024 * 1024 + 1})
    with pytest.raises(IngestError, match="too large"):
        await GitHubFetcher(timeout_seconds=5, max_repo_mb=1, max_file_kb=500).fetch(
            source(), tmp_path / "src"
        )


async def test_fetch_removes_checkout_when_clone_fails_after_writing(
    tmp_path: Path, fake_git: Any
) -> None:
    fake_git(FakeProcess(1, stderr=b"fatal: something"))
    with pytest.raises(IngestError, match="Could not clone"):
        await GitHubFetcher(timeout_seconds=5, max_repo_mb=1, max_file_kb=500).fetch(
            source(), tmp_path / "src"
        )
    assert not (tmp_path / "src").exists()


async def test_fetch_removes_checkout_when_commit_cannot_be_read(
    tmp_path: Path, fake_git: Any
) -> None:
    fake_git(FakeProcess(0), FakeProcess(128, stderr=b"fatal"))
    with pytest.raises(IngestError, match="commit"):
        await GitHubFetcher(timeout_seconds=5, max_repo_mb=1, max_file_kb=500).fetch(
            source(), tmp_path / "src"
        )
    assert not (tmp_path / "src").exists()


async def test_fetch_removes_checkout_when_over_size_limit(tmp_path: Path, fake_git: Any) -> None:
    fake_git(FakeProcess(0), files={"big.bin": 1024 * 1024 + 1})
    with pytest.raises(IngestError, match="too large"):
        await GitHubFetcher(timeout_seconds=5, max_repo_mb=1, max_file_kb=500).fetch(
            source(), tmp_path / "src"
        )
    assert not (tmp_path / "src").exists()
