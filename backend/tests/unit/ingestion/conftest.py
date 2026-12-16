"""Fixtures for ingestion unit tests: small, deterministic settings and a SourceFile builder."""

from collections.abc import Callable
from pathlib import Path

import pytest

from app.core.config import Settings
from app.ingestion.interfaces import SourceFile

type MakeFile = Callable[..., SourceFile]


@pytest.fixture
def make_file() -> MakeFile:
    def _make(path: str, language: str | None = None, abs_path: Path | None = None) -> SourceFile:
        return SourceFile(
            path=path, abs_path=abs_path or Path(path), language=language, size_bytes=1
        )

    return _make


@pytest.fixture
def small_settings(settings: Settings, tmp_path: Path) -> Settings:
    return settings.model_copy(
        update={
            "chunk_max_lines": 8,
            "chunk_overlap_lines": 2,
            "repos_dir": str(tmp_path / "repos"),
            "max_repo_mb": 1,
            "max_files": 50,
            "max_file_kb": 4,
        }
    )
