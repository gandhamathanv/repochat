"""Line-window chunker: fixed windows with overlap; Markdown is split on headings first.

Used for text files and as the fallback for code the tree-sitter chunker can't handle."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import TYPE_CHECKING

from app.ingestion.chunkers._windows import split_lines, windowed_chunks
from app.ingestion.interfaces import Chunker, SourceFile, chunkers
from app.schemas.chunk import ChunkDraft, ChunkKind

if TYPE_CHECKING:
    from app.container import Container

_MARKDOWN_SUFFIXES = (".md", ".markdown", ".mdx")
_HEADING = re.compile(r"^ {0,3}#{1,6}\s+(.+?)\s*#*\s*$")
_FENCE = re.compile(r"^ {0,3}(```|~~~)")


def markdown_sections(lines: Sequence[str]) -> list[tuple[int, int, str | None]]:
    """``(start, end, heading)`` per section; ``#`` lines inside fenced code are not headings."""
    sections: list[tuple[int, int, str | None]] = []
    start, heading, in_fence = 1, None, False
    for number, line in enumerate(lines, start=1):
        if _FENCE.match(line):
            in_fence = not in_fence
            continue
        match = None if in_fence else _HEADING.match(line)
        if match and number > start:
            sections.append((start, number - 1, heading))
            start = number
        if match:
            heading = match.group(1)
    if lines:
        sections.append((start, len(lines), heading))
    return sections


class LineWindowChunker:
    def __init__(self, max_lines: int, overlap: int) -> None:
        self._max_lines = max_lines
        self._overlap = overlap

    def __call__(self, file: SourceFile, text: str) -> list[ChunkDraft]:
        lines = split_lines(text)
        if not lines:
            return []
        kind: ChunkKind = "code" if file.language else "text"
        if file.path.lower().endswith(_MARKDOWN_SUFFIXES):
            sections = markdown_sections(lines)
        else:
            sections = [(1, len(lines), None)]
        chunks: list[ChunkDraft] = []
        for start, end, heading in sections:
            chunks.extend(
                windowed_chunks(
                    file,
                    lines,
                    start,
                    end,
                    symbol=heading,
                    kind=kind,
                    max_lines=self._max_lines,
                    overlap=self._overlap,
                )
            )
        return chunks


@chunkers.register("line_window")
def build(container: Container) -> Chunker:
    settings = container.settings
    return LineWindowChunker(settings.chunk_max_lines, settings.chunk_overlap_lines)
