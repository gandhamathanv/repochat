"""Follow-up rewriting with a light LLM, only when needed.

First user turn -> returned unchanged, no LLM call (most questions are standalone). Later turns
-> one call to ``rewrite_llm`` turns "and where is it called?" into a standalone search query.
The rewritten query is used for retrieval only; the answer prompt keeps the user's own words.
Usage of the call is recorded on the request's tracker (``app.usage.context``). Any LLM failure
falls back to the raw question: a worse query beats a failed request."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import TYPE_CHECKING

from app.core.errors import LLMError
from app.generation.interfaces import PromptSet, QueryRewriter, rewriters
from app.generation.messages import last_user_message, user_turns
from app.llm.interfaces import LLMClient
from app.schemas.chat import ChatMessage
from app.usage.context import record_usage
from app.usage.steps import UsageStepBuilder

if TYPE_CHECKING:
    from app.container import Container

logger = logging.getLogger(__name__)

REWRITE_STEP = "rewrite"


def conversation_prompt(template: str, messages: Sequence[ChatMessage], history_turns: int) -> str:
    history = list(messages[:-1])[-history_turns * 2 :] if history_turns > 0 else []
    lines = [f"{m.role}: {m.content}" for m in history]
    return template.format(conversation="\n".join(lines), question=messages[-1].content)


def clean_query(text: str, max_chars: int) -> str:
    first_line = next((line for line in text.strip().splitlines() if line.strip()), "")
    return first_line.strip().strip("\"'`").strip()[:max_chars]


class LLMRewriter:
    def __init__(
        self, llm: LLMClient, prompt_set: PromptSet, *, history_turns: int, max_query_chars: int
    ) -> None:
        self._llm = llm
        self._prompts = prompt_set
        self._history_turns = history_turns
        self._max_chars = max_query_chars

    async def rewrite(self, messages: Sequence[ChatMessage]) -> str:
        question = last_user_message(messages)
        if user_turns(messages) < 2:
            return question
        prompt = ChatMessage(
            role="user",
            content=conversation_prompt(
                self._prompts.rewrite_user_template, messages, self._history_turns
            ),
        )
        builder = UsageStepBuilder(step=REWRITE_STEP)
        try:
            async for event in self._llm.stream(
                self._prompts.rewrite_system, [prompt], step=REWRITE_STEP
            ):
                builder.feed(event)
        except LLMError as exc:
            logger.warning("query rewrite failed; using raw question", extra={"code": exc.code})
            return question
        record_usage(builder.build())
        query = clean_query(builder.text, self._max_chars)
        return query or question


@rewriters.register("llm")
def build(container: Container) -> QueryRewriter:
    s = container.settings
    return LLMRewriter(
        container.rewrite_llm,
        container.prompt_set,
        history_turns=s.history_turns,
        max_query_chars=s.max_message_chars,
    )
