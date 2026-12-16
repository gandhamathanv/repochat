"""Root README → ``repo_fact`` chunks (split like any text file by the ``line_window`` chunker).

The pipeline drops the ordinary chunk of the same file/line range, so the README is not
indexed twice."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from app.ingestion.interfaces import Chunker, FactExtractor, SourceFile, chunkers, fact_extractors
from app.schemas.chunk import ChunkDraft

if TYPE_CHECKING:
    from app.container import Container


def is_root_readme(path: str) -> bool:
    return "/" not in path and path.lower().startswith("readme")


class ReadmeExtractor:
    def __init__(self, chunker: Chunker) -> None:
        self._chunker = chunker

    def __call__(self, root: Path, files: Sequence[SourceFile]) -> list[ChunkDraft]:
        chunks: list[ChunkDraft] = []
        for file in files:
            if not is_root_readme(file.path):
                continue
            text = file.abs_path.read_text(encoding="utf-8", errors="replace")
            chunks.extend(
                chunk.model_copy(update={"kind": "repo_fact"})
                for chunk in self._chunker(file, text)
            )
        return chunks


@fact_extractors.register("readme")
def build(container: Container) -> FactExtractor:
    return ReadmeExtractor(chunkers.build("line_window", container))
