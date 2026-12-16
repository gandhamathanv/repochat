"""Shallow-clone a public GitHub repository.

Safety: only ``https://github.com/<owner>/<repo>`` (re-validated here, not only in the API),
no credential prompts, hooks disabled, symlinks checked out as plain files, no submodules or
LFS downloads, a hard timeout, and a size cap on the checkout. The destination is removed on
any failure."""

from __future__ import annotations

import asyncio
import logging
import os
import re
import shutil
from pathlib import Path
from typing import TYPE_CHECKING

from app.core.errors import IngestError
from app.ingestion.interfaces import FetchedRepo, SourceFetcher, fetchers
from app.schemas.repo import GITHUB_URL_PATTERN, RepoSource

if TYPE_CHECKING:
    from app.container import Container

logger = logging.getLogger(__name__)

_GIT_CONFIG = (
    "-c",
    "core.hooksPath=/dev/null",
    "-c",
    "core.symlinks=false",
    "-c",
    "protocol.file.allow=never",
    "-c",
    "credential.helper=",
)
_NOT_FOUND_HINTS = ("not found", "could not read username", "authentication failed")
_STDERR_LOG_CHARS = 500


def parse_github_url(url: str) -> tuple[str, str]:
    """Return ``(clean_url, "owner/repo")`` or raise IngestError."""
    if not re.fullmatch(GITHUB_URL_PATTERN, url):
        raise IngestError("Only public https://github.com/<owner>/<repo> URLs are supported.")
    clean = url.rstrip("/").removesuffix(".git")
    owner, repo = clean.removeprefix("https://github.com/").split("/")
    if owner in {".", ".."} or repo in {".", ".."}:
        raise IngestError("Only public https://github.com/<owner>/<repo> URLs are supported.")
    return clean, f"{owner}/{repo}"


def directory_size_bytes(root: Path, skip: str = ".git") -> int:
    total = 0
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = [d for d in dirnames if d != skip]
        for name in filenames:
            path = Path(dirpath) / name
            if not path.is_symlink():
                total += path.stat().st_size
    return total


class GitHubFetcher:
    def __init__(self, *, timeout_seconds: float, max_repo_mb: int, max_file_kb: int) -> None:
        self._timeout = timeout_seconds
        self._max_file_kb = max_file_kb
        self._max_bytes = max_repo_mb * 1024 * 1024

    async def _git(self, *args: str, cwd: Path | None = None) -> tuple[int, str, str]:
        git = shutil.which("git")
        if git is None:
            logger.error("git executable not found")
            raise IngestError("The server cannot clone repositories right now.")
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1"}
        proc = await asyncio.create_subprocess_exec(
            git,
            *_GIT_CONFIG,
            *args,
            cwd=cwd,
            env=env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=self._timeout)
        except TimeoutError:
            proc.kill()
            await proc.wait()
            raise IngestError("Cloning the repository timed out.") from None
        except BaseException:
            proc.kill()  # cancelled (repo deleted mid-clone): do not leave git writing to disk
            await proc.wait()
            raise
        returncode = proc.returncode if proc.returncode is not None else -1
        return returncode, stdout.decode(errors="replace"), stderr.decode(errors="replace")

    async def fetch(self, source: RepoSource, dest: Path) -> FetchedRepo:
        url, name = parse_github_url(source.url or "")
        try:
            return await self._clone(url, name, dest)
        except BaseException:
            await asyncio.to_thread(shutil.rmtree, dest, True)
            raise

    async def _clone(self, url: str, name: str, dest: Path) -> FetchedRepo:
        code, _, stderr = await self._git(
            "clone",
            "--depth",
            "1",
            f"--filter=blob:limit={self._max_file_kb}k",
            "--no-tags",
            "--single-branch",
            "--no-recurse-submodules",
            "--",
            url,
            str(dest),
        )
        if code != 0:
            logger.warning(
                "git clone failed",
                extra={"repo_url": url, "returncode": code, "stderr": stderr[:_STDERR_LOG_CHARS]},
            )
            if any(hint in stderr.lower() for hint in _NOT_FOUND_HINTS):
                raise IngestError("Repository not found or it is private.")
            raise IngestError("Could not clone the repository.")

        size = await asyncio.to_thread(directory_size_bytes, dest)
        if size > self._max_bytes:
            raise IngestError(
                f"Repository is too large ({size // (1024 * 1024)} MB; "
                f"limit {self._max_bytes // (1024 * 1024)} MB)."
            )

        code, stdout, stderr = await self._git("rev-parse", "HEAD", cwd=dest)
        if code != 0:
            logger.warning("git rev-parse failed", extra={"stderr": stderr[:_STDERR_LOG_CHARS]})
            raise IngestError("Could not read the repository's commit.")
        return FetchedRepo(root=dest, name=name, commit_sha=stdout.strip(), url=url)


@fetchers.register("github")
def build(container: Container) -> SourceFetcher:
    settings = container.settings
    return GitHubFetcher(
        timeout_seconds=settings.clone_timeout_seconds,
        max_repo_mb=settings.max_repo_mb,
        max_file_kb=settings.max_file_kb,
    )
