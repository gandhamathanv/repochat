from collections.abc import AsyncIterator, Sequence
from uuid import UUID

from app.core.config import ModelSpec
from app.llm.router import ModelRouter
from app.schemas.chat import ChatEvent, ChatMessage, DoneEvent, Mention, SourcesEvent, TokenEvent
from tests.unit.api.conftest import Fixture, fx
from tests.unit.llm.conftest import FakeProvider, providers_by_model


class RouterPipeline:
    """A tiny real-ish pipeline: streams the answer through a ModelRouter built on fake models."""

    def __init__(self, router: ModelRouter) -> None:
        self._router = router

    async def run(
        self,
        repo_id: UUID,
        messages: Sequence[ChatMessage],
        request_id: str,
        mentions: Sequence[Mention] = (),
    ) -> AsyncIterator[ChatEvent]:
        yield SourcesEvent(sources=[])
        async for event in self._router.stream("sys", messages, step="answer"):
            if hasattr(event, "text"):
                yield TokenEvent(text=event.text)
        yield DoneEvent()


def router_for(fx: Fixture, *providers: FakeProvider) -> ModelRouter:
    return ModelRouter(
        [ModelSpec(model=p.model) for p in providers],
        settings=fx.settings,
        store=fx.state_store,
        balancer=lambda statuses: statuses[0] if statuses else None,
        provider_for=providers_by_model(*providers),
    )


__all__ = ["RouterPipeline", "fx", "router_for"]
