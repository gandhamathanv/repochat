"""Server-sent-event framing for chat events."""

import json
import logging
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import aclosing

from app.core.errors import AppError, LLMRateLimitError
from app.schemas.chat import ChatEvent, ErrorEvent

logger = logging.getLogger(__name__)


def encode_event(event: ChatEvent) -> str:
    data = json.dumps(event.model_dump(mode="json", exclude={"type"}), separators=(",", ":"))
    return f"event: {event.type}\ndata: {data}\n\n"


def error_event(exc: Exception) -> ErrorEvent:
    if isinstance(exc, AppError):
        retry_after = exc.retry_after if isinstance(exc, LLMRateLimitError) else None
        return ErrorEvent(code=exc.code, message=exc.message, retry_after=retry_after)
    return ErrorEvent(code="internal_error", message=AppError.safe_message)


async def sse_frames(
    first: ChatEvent | None, rest: AsyncGenerator[ChatEvent]
) -> AsyncIterator[str]:
    """Frames for an already-primed event stream. A failure mid-stream becomes one ``error``
    frame (HTTP status is already sent), never an exception. ``rest`` is closed with the
    response (client disconnect included) so the pipeline can finish its bookkeeping."""
    async with aclosing(rest):
        try:
            if first is not None:
                yield encode_event(first)
            async for event in rest:
                yield encode_event(event)
        except Exception as exc:
            if not isinstance(exc, AppError):
                logger.exception("chat stream failed")
            yield encode_event(error_event(exc))
