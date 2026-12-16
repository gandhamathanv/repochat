from collections.abc import Callable, Sequence
from dataclasses import dataclass

from app.core.registry import Registry
from app.schemas.chat import Source


@dataclass(frozen=True)
class GuardResult:
    allowed: bool
    reason: str | None = None  # user-safe message when not allowed
    flags: tuple[str, ...] = ()  # logged, not blocking (e.g. "possible_injection")


# Check the user's question before retrieval.
InputGuard = Callable[[str], GuardResult]

# Post-process a finished answer given the sources sent to the model (e.g. strip bad [n]).
OutputGuard = Callable[[str, Sequence[Source]], str]

input_guards: Registry[InputGuard] = Registry("input guard", "app.guardrails.input_guards")
output_guards: Registry[OutputGuard] = Registry("output guard", "app.guardrails.output_guards")
