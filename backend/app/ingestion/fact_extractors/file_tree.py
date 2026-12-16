"""Indexed-file tree → ``repo_fact`` chunk(s) with path ``<repo>``.

Answers "how is the project structured?". Directories deeper than ``TREE_DEPTH`` are collapsed
to a file count; long trees are split into parts of ``TREE_LINES_PER_CHUNK`` lines."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from app.ingestion.interfaces import FactExtractor, SourceFile, fact_extractors
from app.schemas.chunk import ChunkDraft

if TYPE_CHECKING:
    from app.container import Container

REPO_PATH = "<repo>"
TREE_DEPTH = 3
TREE_LINES_PER_CHUNK = 200
_INDENT = "  "


def tree_lines(paths: Sequence[str], depth: int = TREE_DEPTH) -> list[str]:
    """Indented tree; a directory at ``depth`` shows ``name/ (N files)`` instead of children."""
    lines: list[str] = []
    listed: set[str] = set()
    collapsed: set[str] = set()
    for path in sorted(paths):
        parts = path.split("/")
        hidden = False
        for level in range(len(parts) - 1):
            directory = "/".join(parts[: level + 1])
            if directory in collapsed:
                hidden = True
                break
            if directory in listed:
                continue
            listed.add(directory)
            if level + 1 >= depth:
                collapsed.add(directory)
                count = sum(1 for p in paths if p.startswith(directory + "/"))
                lines.append(f"{_INDENT * level}{parts[level]}/ ({count} files)")
                hidden = True
                break
            lines.append(f"{_INDENT * level}{parts[level]}/")
        if not hidden:
            lines.append(f"{_INDENT * (len(parts) - 1)}{parts[-1]}")
    return lines


def language_summary(files: Sequence[SourceFile]) -> str:
    counts = Counter(file.language or "text" for file in files)
    return ", ".join(f"{lang} {n}" for lang, n in counts.most_common())


def extract_file_tree(root: Path, files: Sequence[SourceFile]) -> list[ChunkDraft]:
    if not files:
        return []
    lines = tree_lines([file.path for file in files])
    header = (
        f"Repository file tree ({len(files)} indexed files; by language: {language_summary(files)})"
    )
    parts = [
        lines[i : i + TREE_LINES_PER_CHUNK] for i in range(0, len(lines), TREE_LINES_PER_CHUNK)
    ]
    return [
        ChunkDraft(
            path=REPO_PATH,
            kind="repo_fact",
            symbol="file tree",
            start_line=1,
            end_line=1,
            content="\n".join(
                [header + (f" — part {n}/{len(parts)}" if len(parts) > 1 else "") + ":", *part]
            ),
        )
        for n, part in enumerate(parts, start=1)
    ]


@fact_extractors.register("file_tree")
def build(container: Container) -> FactExtractor:
    return extract_file_tree
