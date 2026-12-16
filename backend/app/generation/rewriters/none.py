"""No rewriting: search with the latest user message as-is."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from app.generation.interfaces import QueryRewriter, rewriters
from app.generation.messages import last_user_message
from app.schemas.chat import ChatMessage

if TYPE_CHECKING:
    from app.container import Container


class PassthroughRewriter:
    async def rewrite(self, messages: Sequence[ChatMessage]) -> str:
        return last_user_message(messages)


@rewriters.register("none")
def build(container: Container) -> QueryRewriter:
    return PassthroughRewriter()
