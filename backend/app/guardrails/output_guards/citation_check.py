"""Remove ``[n]`` markers that do not match a source sent to the model; ``[1, 2]`` -> ``[1][2]``."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from app.guardrails.citations import strip_invalid
from app.guardrails.interfaces import OutputGuard, output_guards
from app.schemas.chat import Source

if TYPE_CHECKING:
    from app.container import Container


def citation_check(answer: str, sources: Sequence[Source]) -> str:
    return strip_invalid(answer, (s.n for s in sources))


@output_guards.register("citation_check")
def build(container: Container) -> OutputGuard:
    return citation_check
