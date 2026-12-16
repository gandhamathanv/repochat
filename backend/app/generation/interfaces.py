from collections.abc import AsyncGenerator, Sequence
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from app.core.registry import Registry
from app.schemas.chat import ChatEvent, ChatMessage, Mention


class QueryRewriter(Protocol):
    async def rewrite(self, messages: Sequence[ChatMessage]) -> str:
        """Return a standalone search query for the last user message (may return it unchanged)."""
        ...


@dataclass(frozen=True)
class PromptSet:
    """A versioned prompt bundle (app/generation/prompts/<version>.py)."""

    version: str
    answer_system: str
    answer_user_template: str  # placeholders: {sources}, {question}
    rewrite_system: str
    rewrite_user_template: str  # placeholders: {conversation}, {question}
    refusal_text: str


class ChatPipeline(Protocol):
    def run(
        self,
        repo_id: UUID,
        messages: Sequence[ChatMessage],
        request_id: str,
        mentions: Sequence[Mention] = (),
    ) -> AsyncGenerator[ChatEvent]:
        """Yield SourcesEvent, TokenEvent*, UsageEvent*, then DoneEvent — or ErrorEvent."""
        ...


rewriters: Registry[QueryRewriter] = Registry("query rewriter", "app.generation.rewriters")
pipelines: Registry[ChatPipeline] = Registry("chat pipeline", "app.generation.pipelines")
prompt_sets: Registry[PromptSet] = Registry("prompt set", "app.generation.prompts")
