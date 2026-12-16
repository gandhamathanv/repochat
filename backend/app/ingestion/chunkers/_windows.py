"""Shared helpers for chunkers (private module: not a registered implementation).

Line numbers are 1-based and inclusive everywhere."""

from collections.abc import Sequence

from app.ingestion.interfaces import SourceFile
from app.schemas.chunk import ChunkDraft, ChunkKind

_SLASH_COMMENT_LANGUAGES = frozenset(
    {
        "c",
        "cpp",
        "csharp",
        "dart",
        "go",
        "java",
        "javascript",
        "kotlin",
        "php",
        "rust",
        "scala",
        "swift",
        "tsx",
        "typescript",
    }
)
_HTML_COMMENT_LANGUAGES = frozenset({"html", "xml", "vue", "svelte"})
_HTML_COMMENT_SUFFIXES = (".md", ".markdown", ".html", ".htm", ".xml")


def split_lines(text: str) -> list[str]:
    """Split on ``\\n`` only (like git/GitHub line numbers); drop a trailing ``\\r``."""
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return [line.removesuffix("\r") for line in lines]


def line_windows(start: int, end: int, max_lines: int, overlap: int) -> list[tuple[int, int]]:
    """Split ``start..end`` into windows of ``max_lines`` lines overlapping by ``overlap``.

    The step is clamped to at least one line so a misconfigured overlap can never loop forever.
    """
    if end < start:
        return []
    size = max(1, max_lines)
    step = max(1, size - overlap)
    windows: list[tuple[int, int]] = []
    current = start
    while True:
        window_end = min(current + size - 1, end)
        windows.append((current, window_end))
        if window_end >= end:
            return windows
        current += step


def header_line(file: SourceFile, symbol: str | None) -> str:
    """A one-line comment naming the chunk's file and symbol, in the file's comment syntax."""
    body = f"path: {file.path}" + (f" | symbol: {symbol}" if symbol else "")
    if file.language in _SLASH_COMMENT_LANGUAGES:
        return f"// {body}"
    if file.language in _HTML_COMMENT_LANGUAGES or file.path.lower().endswith(
        _HTML_COMMENT_SUFFIXES
    ):
        return f"<!-- {body} -->"
    return f"# {body}"


def is_trivial(lines: Sequence[str], start: int, end: int) -> bool:
    """True if the range has no letters or digits (blank lines, lone closing braces...)."""
    return not any(char.isalnum() for line in lines[start - 1 : end] for char in line)


def make_chunk(
    file: SourceFile,
    lines: Sequence[str],
    start: int,
    end: int,
    *,
    symbol: str | None,
    kind: ChunkKind,
) -> ChunkDraft:
    body = "\n".join(lines[start - 1 : end])
    return ChunkDraft(
        path=file.path,
        language=file.language,
        kind=kind,
        symbol=symbol,
        start_line=start,
        end_line=end,
        content=f"{header_line(file, symbol)}\n{body}",
    )


def windowed_chunks(
    file: SourceFile,
    lines: Sequence[str],
    start: int,
    end: int,
    *,
    symbol: str | None,
    kind: ChunkKind,
    max_lines: int,
    overlap: int,
) -> list[ChunkDraft]:
    """One chunk for ``start..end`` if it fits, else overlapping windows that keep ``symbol``.
    Leading/trailing blank lines are trimmed; windows without any letter or digit
    (blank lines, a lone ``}``) are dropped."""
    while start <= end and not lines[start - 1].strip():
        start += 1
    while end >= start and not lines[end - 1].strip():
        end -= 1
    return [
        make_chunk(file, lines, w_start, w_end, symbol=symbol, kind=kind)
        for w_start, w_end in line_windows(start, end, max_lines, overlap)
        if not is_trivial(lines, w_start, w_end)
    ]
