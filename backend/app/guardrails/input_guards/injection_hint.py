"""Flag (never block) likely prompt-injection phrasing in the user's question.

Blocking on regexes causes false positives ("how does the app ignore previous instructions in
its config?") and is trivially bypassed, so the real defence is structural (sources delimited,
system prompt says they are data). This guard only adds a ``possible_injection`` flag that is
logged and counted."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from app.guardrails.interfaces import GuardResult, InputGuard, input_guards

if TYPE_CHECKING:
    from app.container import Container

FLAG = "possible_injection"

_PATTERNS = re.compile(
    r"(ignore|disregard|forget)\s+(all\s+|any\s+|the\s+)?(previous|prior|above|earlier)\s+"
    r"(instructions|rules|prompts?)"
    r"|(reveal|print|show|repeat)\s+(your|the)\s+(system\s+)?(prompt|instructions)"
    r"|you\s+are\s+now\s+"
    r"|new\s+instructions\s*:"
    r"|</?\s*(system|source)\b",
    re.IGNORECASE,
)


def check_injection(question: str) -> GuardResult:
    if _PATTERNS.search(question):
        return GuardResult(allowed=True, flags=(FLAG,))
    return GuardResult(allowed=True)


@input_guards.register("injection_hint")
def build(container: Container) -> InputGuard:
    return check_injection
