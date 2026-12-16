"""Citation parsing shared by the output guard and metrics: ``[n]`` markers in prose only
(fenced and inline code are left untouched, so ``items[0]`` in code is never rewritten)."""

import re
from collections.abc import Callable, Iterable

_CODE = re.compile(r"(```.*?(?:```|$)|`[^`\n]*`)", re.DOTALL)
_GROUP = re.compile(r"\[(\d+(?:\s*,\s*\d+)+)\]")
_MARKER = re.compile(r"\[(\d+)\]")


def _map_prose(text: str, fn: Callable[[str], str]) -> str:
    parts = _CODE.split(text)
    return "".join(part if i % 2 else fn(part) for i, part in enumerate(parts))


def normalise_groups(text: str) -> str:
    """``[1, 2]`` -> ``[1][2]``."""

    def expand(match: re.Match[str]) -> str:
        return "".join(f"[{n.strip()}]" for n in match.group(1).split(","))

    return _map_prose(text, lambda prose: _GROUP.sub(expand, prose))


def cited_numbers(text: str) -> list[int]:
    found: list[int] = []

    def collect(prose: str) -> str:
        found.extend(int(m) for m in _MARKER.findall(prose))
        return prose

    _map_prose(normalise_groups(text), collect)
    return found


def invalid_citations(text: str, valid: Iterable[int]) -> list[int]:
    allowed = set(valid)
    return [n for n in cited_numbers(text) if n not in allowed]


def strip_invalid(text: str, valid: Iterable[int]) -> str:
    allowed = set(valid)

    def keep(match: re.Match[str]) -> str:
        return match.group(0) if int(match.group(1)) in allowed else ""

    return _map_prose(normalise_groups(text), lambda prose: _MARKER.sub(keep, prose))
