from collections.abc import Sequence

from app.schemas.chat import ChatMessage


def last_user_message(messages: Sequence[ChatMessage]) -> str:
    for message in reversed(messages):
        if message.role == "user":
            return message.content
    raise ValueError("conversation has no user message")


def user_turns(messages: Sequence[ChatMessage]) -> int:
    return sum(1 for m in messages if m.role == "user")
