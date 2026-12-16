"""Pure metric functions for the golden-set evals. No I/O, no network: unit-tested offline.

Vocabulary: an *item* is one golden question; its *record* is what the app returned for it
(`sources`, `answer`, `refused`, ...). All path comparisons are exact on repo-relative paths.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

REFUSAL_PHRASE = "i don't know from the indexed code"
HIT_KS = (1, 5)

_CITATION_GROUP = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
_FILE_LIKE = re.compile(r"[\w./-]+\.(?:py|js|jsx|ts|tsx|json|toml|ya?ml|md|txt|cfg|ini|sh|html)\b")


def _normalise(text: str) -> str:
    return text.replace("’", "'").replace("‘", "'").lower()


def hit_at_k(expected: Sequence[str], source_paths: Sequence[str], k: int) -> bool:
    """True if any expected path is among the first `k` retrieved sources."""
    return bool(set(expected) & set(source_paths[:k]))


def reciprocal_rank(expected: Sequence[str], source_paths: Sequence[str]) -> float:
    """1 / (1-based rank of the first source whose path is expected); 0.0 if none."""
    for rank, path in enumerate(source_paths, start=1):
        if path in expected:
            return 1.0 / rank
    return 0.0


def cited_numbers(answer: str) -> set[int]:
    """All citation numbers in the answer; handles `[1]` and `[1, 2]`."""
    numbers: set[int] = set()
    for group in _CITATION_GROUP.findall(answer):
        numbers.update(int(part) for part in group.split(","))
    return numbers


def citations_valid(answer: str, source_numbers: Iterable[int]) -> bool:
    """Every [n] in the answer refers to a source that was actually sent."""
    return cited_numbers(answer) <= set(source_numbers)


def is_refusal(answer: str, refused: bool) -> bool:
    return refused or REFUSAL_PHRASE in _normalise(answer)


def refusal_correct(answerable: bool, answer: str, refused: bool) -> bool:
    """Unanswerable -> must refuse; answerable -> must not refuse."""
    return is_refusal(answer, refused) != answerable


def keyword_recall(answer: str, keywords: Sequence[str]) -> float | None:
    """Share of expected keywords found (case-insensitive substring); None if no keywords."""
    if not keywords:
        return None
    text = _normalise(answer)
    return sum(1 for keyword in keywords if keyword.lower() in text) / len(keywords)


def fabricated_paths(answer: str, source_paths: Sequence[str]) -> list[str]:
    """File-like tokens in the answer that match no retrieved source path.

    A token matches a source if either is a path-suffix of the other (the model often writes
    `users.py` for `api/users.py`). A heuristic: it catches invented files, not wrong claims.
    """
    sources = [path.lower() for path in source_paths]
    found: list[str] = []
    for token in _FILE_LIKE.findall(answer):
        lowered = token.lower().strip("./")
        if not any(s.endswith(lowered) or lowered.endswith(s) for s in sources):
            found.append(token)
    return sorted(set(found))


def served_by_fallback(attempts: Sequence[Mapping[str, Any]]) -> bool:
    """True if the first model tried for the answer step did not serve it."""
    return bool(attempts) and attempts[0].get("outcome") != "ok"


@dataclass
class ItemResult:
    id: str
    category: str
    answerable: bool
    answer: str = ""
    source_paths: list[str] = field(default_factory=list)
    source_numbers: list[int] = field(default_factory=list)
    expected_paths: list[str] = field(default_factory=list)
    expected_keywords: list[str] = field(default_factory=list)
    refused: bool = False
    total_tokens: int | None = None
    latency_s: float | None = None
    model: str | None = None
    fallback: bool = False
    error: str | None = None


def _mean(values: Sequence[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _rate(flags: Sequence[bool]) -> float | None:
    return sum(flags) / len(flags) if flags else None


def summarise(results: Sequence[ItemResult]) -> dict[str, float | int | None]:
    """Aggregate per-item results into the headline metrics (None when not computable)."""
    ok = [r for r in results if r.error is None]
    answerable = [r for r in results if r.answerable]
    retrieval = [r for r in answerable if r.expected_paths]
    answered = [r for r in ok if r.answerable and not is_refusal(r.answer, r.refused)]
    cited = [r for r in ok if cited_numbers(r.answer)]
    recalls = [
        v for r in answered if (v := keyword_recall(r.answer, r.expected_keywords)) is not None
    ]
    unanswerable_ok = [r for r in ok if not r.answerable and not is_refusal(r.answer, r.refused)]

    summary: dict[str, float | int | None] = {
        "items": len(results),
        "errors": len(results) - len(ok),
        "mrr": _mean([reciprocal_rank(r.expected_paths, r.source_paths) for r in retrieval]),
        "citation_rate": _rate([bool(cited_numbers(r.answer)) for r in answered]),
        "citation_validity": _rate([citations_valid(r.answer, r.source_numbers) for r in cited]),
        "refusal_accuracy": _rate([refusal_correct(r.answerable, r.answer, r.refused) for r in ok]),
        "keyword_recall": _mean(recalls),
        "fabricated_path_rate": _rate(
            [bool(fabricated_paths(r.answer, r.source_paths)) for r in ok]
        ),
        "unanswerable_answered": len(unanswerable_ok),
        "avg_latency_s": _mean([r.latency_s for r in ok if r.latency_s is not None]),
        "avg_tokens": _mean([r.total_tokens for r in ok if r.total_tokens is not None]),
        "fallback_rate": _rate([r.fallback for r in ok if r.model is not None]),
    }
    for k in HIT_KS:
        summary[f"hit@{k}"] = _rate(
            [hit_at_k(r.expected_paths, r.source_paths, k) for r in retrieval]
        )
    return summary


HIGHER_IS_BETTER = {
    "hit@1": True,
    "hit@5": True,
    "mrr": True,
    "citation_rate": True,
    "citation_validity": True,
    "refusal_accuracy": True,
    "keyword_recall": True,
    "fabricated_path_rate": False,
    "avg_latency_s": False,
    "avg_tokens": False,
}
_TOLERANCE = 0.02


def compare(before: Mapping[str, Any], after: Mapping[str, Any]) -> tuple[dict[str, str], str]:
    """Per-metric verdict ('better'/'worse'/'same'/'n/a') plus a one-sentence conclusion.

    Every metric in HIGHER_IS_BETTER is counted; nothing is dropped from the conclusion.
    """
    verdicts: dict[str, str] = {}
    for name, higher_better in HIGHER_IS_BETTER.items():
        a, b = before.get(name), after.get(name)
        if a is None or b is None:
            verdicts[name] = "n/a"
            continue
        scale = max(abs(a), 1e-9) if name in ("avg_latency_s", "avg_tokens") else 1.0
        delta = (b - a) / scale
        if abs(delta) <= _TOLERANCE:
            verdicts[name] = "same"
        else:
            verdicts[name] = "better" if (delta > 0) == higher_better else "worse"
    better = [m for m, v in verdicts.items() if v == "better"]
    worse = [m for m, v in verdicts.items() if v == "worse"]
    same = sum(1 for v in verdicts.values() if v == "same")
    conclusion = (
        f"After vs before: {len(better)} metrics better ({', '.join(better) or 'none'}), "
        f"{len(worse)} worse ({', '.join(worse) or 'none'}), {same} within +/-2%."
    )
    return verdicts, conclusion
