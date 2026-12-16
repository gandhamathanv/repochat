"""Walk a fetched repo and pick the files worth indexing.

Skips: .gitignore'd paths (root and nested files), vendored/generated/VCS directories,
lockfiles, minified bundles, ``.env*`` files, symlinks (and anything resolving outside the
root), binaries (null byte in the first 8 KB), empty files and files over ``max_file_kb``.
If more than ``max_files`` remain, source files are preferred (then shallower paths, then
alphabetical) and the cut is logged."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

import pathspec
import tree_sitter_language_pack as language_pack

from app.ingestion.interfaces import FileFilter, SourceFile, file_filters

if TYPE_CHECKING:
    from app.container import Container

logger = logging.getLogger(__name__)

SKIP_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        "vendor",
        "dist",
        "build",
        ".venv",
        "venv",
        "__pycache__",
        "target",
        ".next",
        "coverage",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".tox",
        ".idea",
    }
)
LOCKFILES = frozenset(
    {
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "poetry.lock",
        "uv.lock",
        "Cargo.lock",
        "go.sum",
        "Pipfile.lock",
        "composer.lock",
        "Gemfile.lock",
    }
)
VCS_FILES = frozenset({".gitignore", ".gitattributes", ".gitmodules"})
MINIFIED_SUFFIXES = (".min.js", ".min.css", ".map")
SNIFF_BYTES = 8192

# Indexed as plain text (language None) even when tree-sitter has a grammar for them.
TEXT_SUFFIXES = frozenset(
    {
        ".md",
        ".markdown",
        ".mdx",
        ".txt",
        ".rst",
        ".adoc",
        ".yaml",
        ".yml",
        ".toml",
        ".json",
        ".cfg",
        ".ini",
        ".conf",
        ".env",
        ".csv",
        ".lock",
    }
)
TEXT_NAMES = frozenset(
    {"dockerfile", "makefile", "license", "licence", "readme", "changelog", "procfile"}
)


def detect_language(path: str) -> str | None:
    """tree-sitter language name for code files, None for docs/config/plain text."""
    pure = PurePosixPath(path)
    if pure.suffix.lower() in TEXT_SUFFIXES or pure.name.lower() in TEXT_NAMES:
        return None
    return language_pack.detect_language_from_path(path)


@dataclass(frozen=True)
class _IgnoreRules:
    base: str  # directory of the .gitignore, repo-relative ("" for root)
    spec: pathspec.GitIgnoreSpec


def _load_gitignore(directory: Path, rel_dir: str) -> _IgnoreRules | None:
    gitignore = directory / ".gitignore"
    if not gitignore.is_file() or gitignore.is_symlink():
        return None
    lines = gitignore.read_text(encoding="utf-8", errors="replace").splitlines()
    return _IgnoreRules(rel_dir, pathspec.GitIgnoreSpec.from_lines(lines))


def is_ignored(rel_path: str, is_dir: bool, rules: list[_IgnoreRules]) -> bool:
    """Git semantics, simplified: the deepest .gitignore with a matching pattern decides."""
    decision = False
    for rule in rules:
        prefix = f"{rule.base}/" if rule.base else ""
        if not rel_path.startswith(prefix):
            continue
        candidate = rel_path[len(prefix) :] + ("/" if is_dir else "")
        result = rule.spec.check_file(candidate)
        if result.include is not None:
            decision = result.include
    return decision


def _is_skipped_name(name: str) -> bool:
    lower = name.lower()
    if name in LOCKFILES or name in VCS_FILES:
        return True
    return lower.startswith(".env") or lower.endswith(MINIFIED_SUFFIXES)


def _is_inside(path: Path, root: Path) -> bool:
    return path.resolve().is_relative_to(root)


def _is_binary(path: Path) -> bool:
    with path.open("rb") as handle:
        return b"\0" in handle.read(SNIFF_BYTES)


def _candidates(root: Path, max_file_bytes: int) -> list[tuple[str, Path, int]]:
    """Every file that passes the name/size/ignore rules, as (rel_path, abs_path, size)."""
    found: list[tuple[str, Path, int]] = []
    rules_by_dir: dict[str, list[_IgnoreRules]] = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        directory = Path(dirpath)
        rel_dir = directory.relative_to(root).as_posix()
        rel_dir = "" if rel_dir == "." else rel_dir
        parent_rules = rules_by_dir.get(str(PurePosixPath(rel_dir).parent), [])
        own = _load_gitignore(directory, rel_dir)
        rules = [*parent_rules, own] if own else parent_rules
        rules_by_dir[rel_dir or "."] = rules

        kept_dirs = []
        for name in sorted(dirnames):
            rel = f"{rel_dir}/{name}" if rel_dir else name
            sub = directory / name
            if name in SKIP_DIRS or sub.is_symlink() or is_ignored(rel, True, rules):
                continue
            kept_dirs.append(name)
        dirnames[:] = kept_dirs

        for name in sorted(filenames):
            rel = f"{rel_dir}/{name}" if rel_dir else name
            path = directory / name
            if _is_skipped_name(name) or path.is_symlink() or not path.is_file():
                continue
            if not _is_inside(path, root) or is_ignored(rel, False, rules):
                continue
            size = path.stat().st_size
            if 0 < size <= max_file_bytes:
                found.append((rel, path, size))
    return found


def _priority(item: tuple[str, Path, int]) -> tuple[int, int, str]:
    rel = item[0]
    return (0 if detect_language(rel) else 1, rel.count("/"), rel)


def select_files(root: Path, *, max_files: int, max_file_kb: int) -> list[SourceFile]:
    root = root.resolve()
    candidates = sorted(_candidates(root, max_file_kb * 1024), key=_priority)
    selected: list[SourceFile] = []
    for rel, path, size in candidates:
        if len(selected) >= max_files:
            logger.warning(
                "file limit reached; remaining files not indexed",
                extra={"max_files": max_files, "candidate_files": len(candidates)},
            )
            break
        if _is_binary(path):
            continue
        selected.append(SourceFile(rel, path, detect_language(rel), size))
    selected.sort(key=lambda f: f.path)
    return selected


@file_filters.register("gitignore_limits")
def build(container: Container) -> FileFilter:
    settings = container.settings

    def file_filter(root: Path) -> list[SourceFile]:
        return select_files(root, max_files=settings.max_files, max_file_kb=settings.max_file_kb)

    return file_filter
