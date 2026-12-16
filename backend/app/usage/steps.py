"""Turn an ``LLMClient`` event stream into the answer text and one ``UsageStep``."""

import time
from dataclasses import dataclass, field

from app.llm.interfaces import LLMEvent, LLMUsage, ServedBy, TextDelta
from app.schemas.chat import Attempt, UsageStep

CHARS_PER_TOKEN = 4


def estimate_tokens(text: str) -> int:
    return (len(text) + CHARS_PER_TOKEN - 1) // CHARS_PER_TOKEN


@dataclass
class UsageStepBuilder:
    """Feed every event of one ``LLMClient.stream`` call; ``build`` returns its ``UsageStep``.

    If the stream ended without an ``LLMUsage`` (client abort, mid-stream failure), the step is
    marked ``estimated``: output tokens are chars/4 of the text seen so far and input tokens are
    ``input_tokens_estimate``."""

    step: str
    started: float = field(default_factory=time.perf_counter)
    model: str = "unknown"
    attempts: list[Attempt] = field(default_factory=list)
    usage: LLMUsage | None = None
    parts: list[str] = field(default_factory=list)
    input_tokens_estimate: int = 0

    def feed(self, event: LLMEvent) -> str | None:
        """Consume one event; return the text delta if it was one."""
        if isinstance(event, ServedBy):
            self.model = event.model
            self.attempts = list(event.attempts)
            return None
        if isinstance(event, LLMUsage):
            self.usage = event
            return None
        if isinstance(event, TextDelta):
            self.parts.append(event.text)
            return event.text
        return None

    @property
    def text(self) -> str:
        return "".join(self.parts)

    def build(self) -> UsageStep:
        usage = self.usage or LLMUsage(
            input_tokens=self.input_tokens_estimate,
            output_tokens=estimate_tokens(self.text),
            estimated=True,
        )
        return UsageStep(
            step=self.step,
            model=self.model,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            estimated=usage.estimated,
            latency_ms=round((time.perf_counter() - self.started) * 1000),
            attempts=self.attempts,
        )
