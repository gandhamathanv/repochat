"""Fixture trees are built in tmp_path (committing .gitignore/.env/node_modules fixtures would
interact with the outer repo's own ignore rules)."""

import logging
import os
from pathlib import Path

import pytest

from app.ingestion.file_filters.gitignore_limits import detect_language, select_files


def write(root: Path, rel: str, content: str | bytes = "x = 1\n") -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content)


def paths(root: Path, max_files: int = 100, max_file_kb: int = 4) -> list[str]:
    return [f.path for f in select_files(root, max_files=max_files, max_file_kb=max_file_kb)]


def test_filter_respects_root_and_nested_gitignore(tmp_path: Path) -> None:
    write(tmp_path, ".gitignore", "*.log\ngenerated/\n!keep.log\n")
    write(tmp_path, "app.log", "x")
    write(tmp_path, "keep.log", "x")
    write(tmp_path, "generated/out.py")
    write(tmp_path, "pkg/.gitignore", "local.py\n")
    write(tmp_path, "pkg/local.py")
    write(tmp_path, "pkg/main.py")
    write(tmp_path, "other/local.py")
    assert paths(tmp_path) == ["keep.log", "other/local.py", "pkg/main.py"]


def test_filter_skips_vendored_and_generated_dirs(tmp_path: Path) -> None:
    for skipped in ["node_modules/a.js", ".git/config", "dist/b.js", ".venv/c.py", "build/d.py"]:
        write(tmp_path, skipped)
    write(tmp_path, "src/app.py")
    assert paths(tmp_path) == ["src/app.py"]


def test_filter_skips_lockfiles_env_files_and_minified(tmp_path: Path) -> None:
    for skipped in ["package-lock.json", "uv.lock", "go.sum", ".env", ".env.local", "a.min.js"]:
        write(tmp_path, skipped)
    write(tmp_path, "package.json", "{}")
    assert paths(tmp_path) == ["package.json"]


def test_filter_skips_binary_empty_and_oversized_files(tmp_path: Path) -> None:
    write(tmp_path, "logo.png", b"\x89PNG\x00\x00data")
    write(tmp_path, "empty.py", "")
    write(tmp_path, "huge.py", "x" * 5000)
    write(tmp_path, "ok.py")
    assert paths(tmp_path, max_file_kb=4) == ["ok.py"]


def test_filter_skips_symlinks_including_ones_pointing_outside(tmp_path: Path) -> None:
    outside = tmp_path / "outside.txt"
    outside.write_text("secret")
    root = tmp_path / "repo"
    write(root, "real.py")
    os.symlink(outside, root / "link.txt")
    os.symlink(root / "real.py", root / "alias.py")
    assert paths(root) == ["real.py"]


def test_filter_caps_files_preferring_source_and_logs(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    for name in ["a.txt", "b.md", "deep/x/y.py", "z.py", "m.ts"]:
        write(tmp_path, name)
    with caplog.at_level(logging.WARNING):
        selected = paths(tmp_path, max_files=2)
    assert selected == ["m.ts", "z.py"]
    assert "file limit reached" in caplog.text


@pytest.mark.parametrize(
    ("path", "language"),
    [
        ("a.py", "python"),
        ("web/a.tsx", "tsx"),
        ("a.ts", "typescript"),
        ("README.md", None),
        ("notes.txt", None),
        ("config.yaml", None),
        ("package.json", None),
        ("Dockerfile", None),
    ],
)
def test_detect_language_code_vs_text(path: str, language: str | None) -> None:
    assert detect_language(path) == language
