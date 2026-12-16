"""Golden-set eval runner. Drives a running backend ONLY through its HTTP API.

    uv run python -m tests.evals.run_evals --base-url http://localhost:8000 [--limit N]
    uv run python -m tests.evals.run_evals --compare results/before.json results/after.json

Real model calls happen server-side, so this is opt-in and never part of `pytest -q`.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from tests.evals import metrics
from tests.evals.metrics import ItemResult

EVALS_DIR = Path(__file__).parent
GOLDEN_PATH = EVALS_DIR / "golden.json"
RESULTS_DIR = EVALS_DIR / "results"

DEFAULT_DELAY_S = 4.0
INGEST_TIMEOUT_S = 900.0
INGEST_POLL_S = 3.0
CHAT_READ_TIMEOUT_S = 120.0
MAX_RATE_LIMIT_WAIT_S = 120.0
DEFAULT_RATE_LIMIT_WAIT_S = 30.0
TERMINAL_STATUSES = {"ready", "failed"}


class EvalError(RuntimeError):
    """The eval could not run (ingestion failed, API unreachable, ...)."""


@dataclass
class EvalConfig:
    base_url: str
    repo_url: str | None = None
    limit: int | None = None
    delay_s: float = DEFAULT_DELAY_S
    ingest_timeout_s: float = INGEST_TIMEOUT_S
    golden_path: Path = GOLDEN_PATH
    label: str = ""


@dataclass
class ChatOutcome:
    sources: list[dict[str, Any]] = field(default_factory=list)
    answer: str = ""
    usage: dict[str, Any] | None = None
    timings_ms: dict[str, Any] = field(default_factory=dict)
    refused: bool = False
    error: dict[str, Any] | None = None
    http_status: int = 200


def load_golden(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def parse_sse(lines: Iterable[str]) -> Iterator[tuple[str, dict[str, Any]]]:
    """Yield (event, data) per frame: `event: x` / `data: {json}` lines, blank line ends a frame."""
    event: str | None = None
    data_parts: list[str] = []
    for line in lines:
        if line == "":
            if event is not None and data_parts:
                yield event, json.loads("\n".join(data_parts))
            event, data_parts = None, []
        elif line.startswith("event:"):
            event = line[len("event:") :].strip()
        elif line.startswith("data:"):
            data_parts.append(line[len("data:") :].strip())
    if event is not None and data_parts:
        yield event, json.loads("\n".join(data_parts))


def fold_events(events: Iterable[tuple[str, dict[str, Any]]]) -> ChatOutcome:
    outcome = ChatOutcome()
    tokens: list[str] = []
    for event, data in events:
        if event == "sources":
            outcome.sources = data.get("sources", [])
        elif event == "token":
            tokens.append(data.get("text", ""))
        elif event == "usage":
            outcome.usage = data.get("usage") or outcome.usage
        elif event == "done":
            outcome.usage = data.get("usage") or outcome.usage
            outcome.timings_ms = data.get("timings_ms") or {}
            outcome.refused = bool(data.get("refused", False))
        elif event == "error":
            outcome.error = data
    outcome.answer = "".join(tokens)
    return outcome


def _normalise_url(url: str) -> str:
    return url.strip().rstrip("/").removesuffix(".git").lower()


def ensure_repo(client: httpx.Client, repo_url: str, timeout_s: float) -> dict[str, Any]:
    """Reuse a ready (or in-progress) repo with this URL, else ingest it; poll until terminal."""
    listing = client.get("/api/repos")
    listing.raise_for_status()
    wanted = _normalise_url(repo_url)
    repo = next(
        (
            r
            for r in listing.json()
            if _normalise_url(r.get("url") or "") == wanted and r["status"] != "failed"
        ),
        None,
    )
    if repo is None:
        created = client.post("/api/repos", json={"url": repo_url})
        created.raise_for_status()
        repo = created.json()
    deadline = time.monotonic() + timeout_s
    while repo["status"] not in TERMINAL_STATUSES:
        if time.monotonic() > deadline:
            raise EvalError(f"ingestion timed out after {timeout_s:.0f}s (status {repo['status']})")
        print(f"  ingesting: {repo['status']} {repo.get('progress', 0):.0%}", file=sys.stderr)
        time.sleep(INGEST_POLL_S)
        polled = client.get(f"/api/repos/{repo['id']}")
        polled.raise_for_status()
        repo = polled.json()
    if repo["status"] == "failed":
        raise EvalError(f"ingestion failed: {repo.get('error')}")
    return dict(repo)


def chat_once(client: httpx.Client, repo_id: str, messages: list[dict[str, str]]) -> ChatOutcome:
    body = {"repo_id": repo_id, "messages": messages}
    with client.stream("POST", "/api/chat", json=body) as response:
        if response.status_code != 200:
            response.read()
            try:
                error = response.json().get("error", {})
            except ValueError:
                error = {"code": "http_error", "message": response.text[:200]}
            retry_after = response.headers.get("retry-after")
            if retry_after:
                error["retry_after"] = float(retry_after)
            return ChatOutcome(error=error, http_status=response.status_code)
        return fold_events(parse_sse(response.iter_lines()))


def ask(client: httpx.Client, repo_id: str, messages: list[dict[str, str]]) -> ChatOutcome:
    """One question; on llm_rate_limited wait the advertised retry_after, then retry once."""
    outcome = chat_once(client, repo_id, messages)
    if outcome.error and outcome.error.get("code") == "llm_rate_limited":
        wait = min(
            float(outcome.error.get("retry_after") or DEFAULT_RATE_LIMIT_WAIT_S),
            MAX_RATE_LIMIT_WAIT_S,
        )
        print(f"  rate limited, waiting {wait:.0f}s then retrying once", file=sys.stderr)
        time.sleep(wait + 1)
        outcome = chat_once(client, repo_id, messages)
    return outcome


def _answer_step(usage: dict[str, Any] | None) -> dict[str, Any] | None:
    steps = (usage or {}).get("steps", [])
    return next((s for s in steps if s.get("step") == "answer"), None)


def to_item_result(item: dict[str, Any], outcome: ChatOutcome, latency_s: float) -> ItemResult:
    step = _answer_step(outcome.usage)
    total = ((outcome.usage or {}).get("total") or {}).get("total")
    error = None
    if outcome.error:
        error = f"{outcome.error.get('code')}: {outcome.error.get('message')}"
    return ItemResult(
        id=item["id"],
        category=item["category"],
        answerable=item["answerable"],
        answer=outcome.answer,
        source_paths=[s["path"] for s in outcome.sources],
        source_numbers=[s["n"] for s in outcome.sources],
        expected_paths=item.get("expected_paths", []),
        expected_keywords=item.get("expected_keywords", []),
        refused=outcome.refused,
        total_tokens=total,
        latency_s=latency_s,
        model=step["model"] if step else None,
        fallback=metrics.served_by_fallback(step.get("attempts", [])) if step else False,
        error=error,
    )


def item_row(result: ItemResult) -> dict[str, Any]:
    """Per-item computed metrics, for the table and the JSON file."""
    recall = metrics.keyword_recall(result.answer, result.expected_keywords)
    return {
        "hit@5": metrics.hit_at_k(result.expected_paths, result.source_paths, 5)
        if result.expected_paths
        else None,
        "rr": metrics.reciprocal_rank(result.expected_paths, result.source_paths)
        if result.expected_paths
        else None,
        "citations_valid": metrics.citations_valid(result.answer, result.source_numbers),
        "n_citations": len(metrics.cited_numbers(result.answer)),
        "refusal_ok": metrics.refusal_correct(result.answerable, result.answer, result.refused),
        "keyword_recall": recall,
        "fabricated_paths": metrics.fabricated_paths(result.answer, result.source_paths),
    }


def run_evals(config: EvalConfig) -> dict[str, Any]:
    golden = load_golden(config.golden_path)
    repo_url = config.repo_url or golden["repo"]["url"]
    pinned_sha = golden["repo"]["commit_sha"]
    items = golden["items"][: config.limit] if config.limit else golden["items"]

    timeout = httpx.Timeout(30.0, read=CHAT_READ_TIMEOUT_S)
    with httpx.Client(base_url=config.base_url, timeout=timeout) as client:
        repo = ensure_repo(client, repo_url, config.ingest_timeout_s)
        ingested_sha = repo.get("commit_sha") or ""
        sha_matches = bool(ingested_sha) and ingested_sha.startswith(
            pinned_sha[: len(ingested_sha)]
        )
        if not sha_matches:
            print(
                f"WARNING: ingested commit {ingested_sha or '?'} != pinned {pinned_sha}; "
                "expected answers may be stale.",
                file=sys.stderr,
            )
        records: list[dict[str, Any]] = []
        results: list[ItemResult] = []
        for index, item in enumerate(items):
            if index and config.delay_s > 0:
                time.sleep(config.delay_s)
            messages = [*item.get("history", []), {"role": "user", "content": item["question"]}]
            print(f"[{index + 1}/{len(items)}] {item['id']}", file=sys.stderr)
            started = time.monotonic()
            outcome = ask(client, repo["id"], messages)
            result = to_item_result(item, outcome, time.monotonic() - started)
            results.append(result)
            records.append(
                {
                    "id": item["id"],
                    "category": item["category"],
                    "question": item["question"],
                    "answerable": item["answerable"],
                    "answer": result.answer,
                    "refused": result.refused,
                    "sources": [
                        {k: s.get(k) for k in ("n", "path", "start_line", "end_line", "symbol")}
                        for s in outcome.sources
                    ],
                    "usage": outcome.usage,
                    "timings_ms": outcome.timings_ms,
                    "model": result.model,
                    "fallback": result.fallback,
                    "latency_s": result.latency_s,
                    "error": result.error,
                    "metrics": item_row(result),
                }
            )
    return {
        "timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
        "label": config.label,
        "base_url": config.base_url,
        "repo_url": repo_url,
        "pinned_sha": pinned_sha,
        "ingested_sha": ingested_sha,
        "sha_matches": sha_matches,
        "summary": metrics.summarise(results),
        "items": records,
    }


def _fmt(value: object) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "Y" if value else "N"
    if isinstance(value, float):
        return f"{value:.2f}"
    return str(value)


def format_table(report: dict[str, Any]) -> str:
    header = (
        f"{'id':<20} {'cat':<12} {'hit@5':>5} {'rr':>5} {'cite':>4} {'ref':>4} "
        f"{'kw':>5} {'tok':>6} {'sec':>6}  model"
    )
    lines = [header, "-" * len(header)]
    for rec in report["items"]:
        row = rec["metrics"]
        tokens = ((rec.get("usage") or {}).get("total") or {}).get("total")
        lines.append(
            f"{rec['id']:<20} {rec['category']:<12} {_fmt(row['hit@5']):>5} {_fmt(row['rr']):>5} "
            f"{_fmt(row['citations_valid']):>4} {_fmt(row['refusal_ok']):>4} "
            f"{_fmt(row['keyword_recall']):>5} {_fmt(tokens):>6} {_fmt(rec['latency_s']):>6}  "
            f"{rec['model'] or '-'}{'  ERR ' + rec['error'] if rec['error'] else ''}"
        )
    lines += ["", "Summary"]
    lines += [f"  {name:<24} {_fmt(value)}" for name, value in report["summary"].items()]
    return "\n".join(lines)


def format_comparison(before: dict[str, Any], after: dict[str, Any]) -> str:
    verdicts, conclusion = metrics.compare(before["summary"], after["summary"])
    lines = [
        f"{'metric':<24} {'before':>10} {'after':>10}  verdict",
        f"{'(label)':<24} {before.get('label') or before['timestamp']:>10.10} "
        f"{after.get('label') or after['timestamp']:>10.10}",
    ]
    for name, verdict in verdicts.items():
        lines.append(
            f"{name:<24} {_fmt(before['summary'].get(name)):>10} "
            f"{_fmt(after['summary'].get(name)):>10}  {verdict}"
        )
    return "\n".join([*lines, "", conclusion])


def write_report(report: dict[str, Any], out: Path | None) -> Path:
    if out is None:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        out = RESULTS_DIR / f"{stamp}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return out


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the golden-set evals against a live backend.")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--repo-url", help="override the repo URL from golden.json")
    parser.add_argument("--limit", type=int, help="only run the first N questions")
    parser.add_argument(
        "--delay", type=float, default=DEFAULT_DELAY_S, help="seconds between questions"
    )
    parser.add_argument("--ingest-timeout", type=float, default=INGEST_TIMEOUT_S)
    parser.add_argument("--label", default="", help="free-text config label stored in the results")
    parser.add_argument("--out", type=Path, help="results file (default results/<timestamp>.json)")
    parser.add_argument(
        "--compare",
        nargs=2,
        metavar=("BEFORE", "AFTER"),
        type=Path,
        help="print two results files side by side instead of running",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.compare:
        before, after = (json.loads(p.read_text(encoding="utf-8")) for p in args.compare)
        print(format_comparison(before, after))
        return 0
    config = EvalConfig(
        base_url=args.base_url,
        repo_url=args.repo_url,
        limit=args.limit,
        delay_s=args.delay,
        ingest_timeout_s=args.ingest_timeout,
        label=args.label,
    )
    try:
        report = run_evals(config)
    except (EvalError, httpx.HTTPError) as exc:
        print(f"eval aborted: {exc}", file=sys.stderr)
        return 2
    print(format_table(report))
    print(f"\nresults written to {write_report(report, args.out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
