from collections.abc import AsyncIterator, Sequence

from app.core.config import ModelSpec
from app.llm.interfaces import LLMProvider, LLMUsage, TextDelta
from app.schemas.chat import ChatMessage

Script = Sequence[TextDelta | LLMUsage | Exception]


class FakeClock:
    def __init__(self, now: float = 1_700_000_000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


class FakeProvider:
    """Each call to ``stream`` consumes the next script: events are yielded, exceptions raised."""

    def __init__(self, model: str, *scripts: Script) -> None:
        self._model = model
        self._scripts = list(scripts)
        self.calls = 0

    @property
    def model(self) -> str:
        return self._model

    async def stream(
        self, system: str, messages: Sequence[ChatMessage], *, max_output_tokens: int
    ) -> AsyncIterator[TextDelta | LLMUsage]:
        script = self._scripts[min(self.calls, len(self._scripts) - 1)]
        self.calls += 1
        for item in script:
            if isinstance(item, Exception):
                raise item
            yield item


def ok(text: str = "hi", tokens: tuple[int, int] = (10, 5)) -> Script:
    return [TextDelta(text), LLMUsage(*tokens)]


def providers_by_model(*providers: FakeProvider):  # type: ignore[no-untyped-def]
    table = {p.model: p for p in providers}

    def provider_for(spec: ModelSpec) -> LLMProvider:
        return table[spec.model]

    return provider_for
