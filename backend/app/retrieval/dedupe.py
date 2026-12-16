"""Drop retrieved code chunks that mostly repeat higher-ranked chunks of the same file.

A chunk is dropped when the lines it shares with the already-kept chunks of the same path (the
union of their inclusive line ranges) cover at least ``ratio`` of the chunk's own length, so a
small high-ranked chunk never hides a much larger one. ``ratio`` 0 turns dedupe off; 1.0 drops only
a chunk fully covered by kept ones. Repo facts are never dropped nor used as anchors: they are
summaries that legitimately share paths/lines with code."""

from collections.abc import Sequence

from app.schemas.chunk import Chunk, ScoredChunk


def covered_share(candidate: Chunk, kept: Sequence[Chunk]) -> float:
    """Fraction of ``candidate``'s lines that lie in the union of same-path ``kept`` ranges."""
    spans = sorted(
        (max(k.start_line, candidate.start_line), min(k.end_line, candidate.end_line))
        for k in kept
        if k.path == candidate.path
    )
    covered = 0
    reach = candidate.start_line - 1
    for start, end in spans:
        if end < start:
            continue
        start = max(start, reach + 1)
        if end >= start:
            covered += end - start + 1
            reach = end
    return covered / (candidate.end_line - candidate.start_line + 1)


def drop_overlapping(
    ranked: Sequence[ScoredChunk], ratio: float, anchors: Sequence[ScoredChunk] = ()
) -> list[ScoredChunk]:
    """``ranked`` minus chunks covered by an ``anchor`` or an earlier kept chunk; order kept."""
    if ratio <= 0:
        return list(ranked)
    kept_code = [a.chunk for a in anchors if a.chunk.kind != "repo_fact"]
    result: list[ScoredChunk] = []
    for hit in ranked:
        if hit.chunk.kind != "repo_fact":
            if covered_share(hit.chunk, kept_code) >= ratio:
                continue
            kept_code.append(hit.chunk)
        result.append(hit)
    return result
