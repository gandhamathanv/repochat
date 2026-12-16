"""Safely extract an uploaded .zip.

Rejects: absolute paths and ``..`` (zip-slip), symlink entries, encrypted entries, more than
``20 × max_files`` entries, and more than ``max_repo_mb`` uncompressed (checked from headers
and again while streaming, since headers can lie). macOS ``__MACOSX/`` and ``.DS_Store``
entries are ignored. If everything sits in one top-level folder, that folder is stripped."""

from __future__ import annotations

import asyncio
import logging
import shutil
import stat
import zipfile
import zlib
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from app.core.errors import IngestError
from app.ingestion.interfaces import FetchedRepo, SourceFetcher, fetchers
from app.schemas.repo import RepoSource

if TYPE_CHECKING:
    from app.container import Container

logger = logging.getLogger(__name__)

ENTRIES_PER_FILE_LIMIT = 20
_COPY_CHUNK = 1024 * 1024
_JUNK_PREFIXES = ("__MACOSX/",)
_JUNK_NAMES = frozenset({".DS_Store"})


def _entry_parts(info: zipfile.ZipInfo) -> tuple[str, ...]:
    """Validated path components of an entry, or IngestError for unsafe names."""
    name = info.filename.replace("\\", "/")
    pure = PurePosixPath(name)
    first = pure.parts[0] if pure.parts else ""
    if name.startswith("/") or ":" in first or ".." in pure.parts:
        raise IngestError("The zip contains unsafe paths.")
    if stat.S_ISLNK(info.external_attr >> 16):
        raise IngestError("The zip contains symbolic links, which are not allowed.")
    if info.flag_bits & 0x1:
        raise IngestError("Encrypted zip files are not supported.")
    return tuple(part for part in pure.parts if part not in {"", "."})


def _is_junk(parts: tuple[str, ...]) -> bool:
    return not parts or f"{parts[0]}/".startswith(_JUNK_PREFIXES) or parts[-1] in _JUNK_NAMES


def _common_folder(entries: list[tuple[zipfile.ZipInfo, tuple[str, ...]]]) -> str | None:
    tops = {parts[0] for _, parts in entries}
    if len(tops) != 1:
        return None
    only = next(iter(tops))
    files_at_top = any(len(parts) == 1 and not info.is_dir() for info, parts in entries)
    return None if files_at_top else only


def extract_zip(zip_path: Path, dest: Path, *, max_bytes: int, max_entries: int) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    with zipfile.ZipFile(zip_path) as archive:
        infos = archive.infolist()
        if len(infos) > max_entries:
            raise IngestError(f"The zip has too many entries (limit {max_entries}).")
        entries = [(info, _entry_parts(info)) for info in infos]
        entries = [(info, parts) for info, parts in entries if not _is_junk(parts)]
        if sum(info.file_size for info, _ in entries) > max_bytes:
            raise IngestError(f"The zip is too large when extracted (limit {_mb(max_bytes)} MB).")
        strip = _common_folder(entries)
        written = 0
        for info, parts in entries:
            rel = parts[1:] if strip else parts
            if info.is_dir() or not rel:
                continue
            target = root.joinpath(*rel)
            if not target.resolve().is_relative_to(root):
                raise IngestError("The zip contains unsafe paths.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, target.open("wb") as sink:
                while block := source.read(_COPY_CHUNK):
                    written += len(block)
                    if written > max_bytes:
                        raise IngestError(
                            f"The zip is too large when extracted (limit {_mb(max_bytes)} MB)."
                        )
                    sink.write(block)


def _mb(size: int) -> int:
    return size // (1024 * 1024)


class ZipFetcher:
    def __init__(self, *, max_repo_mb: int, max_files: int) -> None:
        self._max_bytes = max_repo_mb * 1024 * 1024
        self._max_entries = max_files * ENTRIES_PER_FILE_LIMIT

    async def fetch(self, source: RepoSource, dest: Path) -> FetchedRepo:
        if not source.zip_path:
            raise IngestError("No zip file was provided.")
        zip_path = Path(source.zip_path)
        try:
            await asyncio.to_thread(
                extract_zip,
                zip_path,
                dest,
                max_bytes=self._max_bytes,
                max_entries=self._max_entries,
            )
        except IngestError:
            await asyncio.to_thread(shutil.rmtree, dest, True)
            raise
        except FileNotFoundError as exc:
            logger.warning("uploaded zip missing", extra={"zip_path": str(zip_path)})
            raise IngestError("The uploaded zip file is no longer available.") from exc
        except (OSError, ValueError) as exc:
            logger.warning("zip entries could not be written", extra={"error": repr(exc)})
            await asyncio.to_thread(shutil.rmtree, dest, True)
            raise IngestError("The zip contains entries that cannot be extracted.") from exc
        except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError) as exc:
            logger.warning("zip extraction failed", extra={"error": repr(exc)})
            await asyncio.to_thread(shutil.rmtree, dest, True)
            raise IngestError("The zip file is corrupt or uses an unsupported format.") from exc
        return FetchedRepo(root=dest, name=zip_path.stem)


@fetchers.register("zip")
def build(container: Container) -> SourceFetcher:
    settings = container.settings
    return ZipFetcher(max_repo_mb=settings.max_repo_mb, max_files=settings.max_files)
