"""Reject empty or over-long questions before any retrieval or LLM cost."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.guardrails.interfaces import GuardResult, InputGuard, input_guards

if TYPE_CHECKING:
    from app.container import Container


def check_length(question: str, *, max_chars: int) -> GuardResult:
    if not question.strip():
        return GuardResult(allowed=False, reason="Please enter a question.")
    if len(question) > max_chars:
        return GuardResult(
            allowed=False, reason=f"Questions are limited to {max_chars} characters."
        )
    return GuardResult(allowed=True)


@input_guards.register("length")
def build(container: Container) -> InputGuard:
    max_chars = container.settings.max_message_chars

    def guard(question: str) -> GuardResult:
        return check_length(question, max_chars=max_chars)

    return guard
