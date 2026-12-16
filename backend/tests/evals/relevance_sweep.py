"""Pick a data-backed `min_relevance`: compare best-cosine of answerable vs unanswerable questions.

The retriever gate compares `min_relevance` with the BEST cosine similarity of the vector leg
(`1 - (embedding <=> query)`). This script measures that number for every golden item, then
sweeps candidate thresholds. No LLM calls: only the local embedder and Postgres are used.

    uv run python -m tests.evals.relevance_sweep --repo-id <uuid>      # needs the docker stack
    uv run python -m tests.evals.relevance_sweep --from-file results/relevance_<ts>.json

Collection runs inside the `backend` container (model cached, DATABASE_URL set): this file is
piped to `python -` there, so everything above the `inside` section must stay stdlib-only.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

EVALS_DIR = Path(__file__).parent
GOLDEN_PATH = EVALS_DIR / "golden.json"
RESULTS_DIR = EVALS_DIR / "results"

DEFAULT_COMPOSE_PROJECT = "codedocs"
DEFAULT_SERVICE = "backend"
DEFAULT_MARGIN = 0.02
SWEEP_STEP = 0.01
QUESTIONS_ENV = "RELEVANCE_QUESTIONS"
RESULT_MARKER = "RELEVANCE_RESULT "


@dataclass(frozen=True)
class ItemScore:
    id: str
    answerable: bool
    best_cosine: float


@dataclass(frozen=True)
class SweepRow:
    threshold: float
    answerable_kept: float
    unanswerable_refused: float


@dataclass(frozen=True)
class Summary:
    min_answerable: float
    max_unanswerable: float
    gap: float
    overlap: bool
    margin: float
    recommended: float


def _share(flags: list[bool]) -> float:
    return sum(flags) / len(flags) if flags else 0.0


def sweep(scores: list[ItemScore], thresholds: list[float]) -> list[SweepRow]:
    """Per threshold: answerable kept (best >= t) and unanswerable refused (best < t)."""
    answerable = [s.best_cosine for s in scores if s.answerable]
    unanswerable = [s.best_cosine for s in scores if not s.answerable]
    return [
        SweepRow(
            threshold=t,
            answerable_kept=_share([c >= t for c in answerable]),
            unanswerable_refused=_share([c < t for c in unanswerable]),
        )
        for t in thresholds
    ]


def candidate_thresholds(scores: list[ItemScore], step: float = SWEEP_STEP) -> list[float]:
    """Evenly spaced thresholds covering the observed range."""
    if not scores:
        return []
    low = int(min(s.best_cosine for s in scores) / step)
    high = int(max(s.best_cosine for s in scores) / step) + 1
    return [round(i * step, 4) for i in range(low, high + 1)]


def summarize(scores: list[ItemScore], margin: float = DEFAULT_MARGIN) -> Summary:
    """Recommend the highest threshold that keeps every answerable item, minus a safety margin."""
    answerable = [s.best_cosine for s in scores if s.answerable]
    unanswerable = [s.best_cosine for s in scores if not s.answerable]
    if not answerable or not unanswerable:
        raise ValueError("need at least one answerable and one unanswerable item")
    lowest, highest = min(answerable), max(unanswerable)
    return Summary(
        min_answerable=lowest,
        max_unanswerable=highest,
        gap=lowest - highest,
        overlap=highest >= lowest,
        margin=margin,
        recommended=round(max(lowest - margin, 0.0), 4),
    )


def format_table(scores: list[ItemScore], summary: Summary) -> str:
    lines = [f"{'id':<22}{'answerable':<12}best_cosine"]
    lines += [
        f"{s.id:<22}{str(s.answerable):<12}{s.best_cosine:.4f}"
        for s in sorted(scores, key=lambda s: s.best_cosine, reverse=True)
    ]
    lines += [
        "",
        f"min answerable   {summary.min_answerable:.4f}",
        f"max unanswerable {summary.max_unanswerable:.4f}",
        f"gap              {summary.gap:+.4f}"
        + ("  (DISTRIBUTIONS OVERLAP)" if summary.overlap else ""),
        f"recommended      {summary.recommended:.4f}  (min answerable - margin {summary.margin})",
        "",
        f"{'threshold':<11}{'answerable_kept':<17}unanswerable_refused",
    ]
    lines += [
        f"{r.threshold:<11.2f}{r.answerable_kept:<17.2f}{r.unanswerable_refused:.2f}"
        for r in sweep(scores, candidate_thresholds(scores))
    ]
    return "\n".join(lines)


def load_questions(golden_path: Path = GOLDEN_PATH) -> list[dict[str, Any]]:
    """The text the retriever sees: the standalone `question` (history is rewritten away)."""
    items = json.loads(golden_path.read_text())["items"]
    return [
        {"id": i["id"], "answerable": i["answerable"], "question": i["question"]} for i in items
    ]


# ---- host side: drive the container ----


def collect_via_docker(
    repo_id: str, questions: list[dict[str, Any]], project: str, service: str
) -> list[ItemScore]:
    command = [
        "docker", "compose", "-p", project, "exec", "-T",
        "-e", f"{QUESTIONS_ENV}={json.dumps(questions)}",
        service, "python", "-", "--inside", "--repo-id", repo_id,
    ]  # fmt: skip
    proc = subprocess.run(  # noqa: S603 - fixed argv, no shell
        command, input=Path(__file__).read_text(), capture_output=True, text=True, check=False
    )
    if proc.returncode != 0:
        raise RuntimeError(f"collection failed in container:\n{proc.stderr.strip()}")
    for line in proc.stdout.splitlines():
        if line.startswith(RESULT_MARKER):
            return [ItemScore(**row) for row in json.loads(line[len(RESULT_MARKER) :])]
    raise RuntimeError("container produced no result line")


# ---- inside the container: app imports are lazy so the host import stays light ----


async def _best_cosines(repo_id: str, questions: list[dict[str, Any]]) -> list[ItemScore]:
    from uuid import UUID

    from app.container import Container
    from app.core.config import get_settings
    from app.storage.db import Database

    settings = get_settings()
    db = Database(settings.database_url, min_size=1, max_size=2)
    await db.open()
    try:
        container = Container(settings, db)
        scores: list[ItemScore] = []
        for q in questions:
            vector = container.embedder.embed_query(q["question"])
            hits = await container.vector_store.query(UUID(repo_id), vector, 1)
            best = hits[0].score if hits else 0.0
            scores.append(ItemScore(q["id"], bool(q["answerable"]), float(best)))
        return scores
    finally:
        await db.close()


def inside(repo_id: str) -> None:
    questions = json.loads(os.environ[QUESTIONS_ENV])
    scores = asyncio.run(_best_cosines(repo_id, questions))
    print(RESULT_MARKER + json.dumps([asdict(s) for s in scores]))


# ---- CLI ----


def write_results(scores: list[ItemScore], summary: Summary, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"relevance_{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}.json"
    payload = {
        "items": [asdict(s) for s in scores],
        "summary": asdict(summary),
        "sweep": [asdict(r) for r in sweep(scores, candidate_thresholds(scores))],
    }
    path.write_text(json.dumps(payload, indent=2) + "\n")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0] if __doc__ else None)
    parser.add_argument("--repo-id", help="id of the ingested eval repo")
    parser.add_argument("--from-file", type=Path, help="re-analyse a saved relevance_*.json")
    parser.add_argument("--inside", action="store_true", help="internal: run in the container")
    parser.add_argument("--margin", type=float, default=DEFAULT_MARGIN)
    parser.add_argument("--project", default=DEFAULT_COMPOSE_PROJECT)
    parser.add_argument("--service", default=DEFAULT_SERVICE)
    parser.add_argument("--out", type=Path, default=RESULTS_DIR)
    args = parser.parse_args(argv)

    if args.inside:
        inside(args.repo_id)
        return 0
    if args.from_file:
        scores = [ItemScore(**row) for row in json.loads(args.from_file.read_text())["items"]]
    elif args.repo_id:
        scores = collect_via_docker(args.repo_id, load_questions(), args.project, args.service)
    else:
        parser.error("give --repo-id or --from-file")
    summary = summarize(scores, args.margin)
    print(format_table(scores, summary))
    if not args.from_file:
        print(f"\nwrote {write_results(scores, summary, args.out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
