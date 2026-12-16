from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.api.deps import ContainerDep
from app.api.sse import sse_frames
from app.core.config import Settings
from app.core.errors import InvalidInputError
from app.core.logging import request_id_var
from app.generation.preconditions import ensure_repo_ready
from app.schemas.chat import ChatRequest

router = APIRouter(prefix="/api", tags=["chat"])


def validated_chat_request(body: ChatRequest, container: ContainerDep) -> ChatRequest:
    settings: Settings = container.settings
    if len(body.messages) > settings.max_messages:
        raise InvalidInputError(f"At most {settings.max_messages} messages are allowed.")
    if any(len(m.content) > settings.max_message_chars for m in body.messages):
        raise InvalidInputError(
            f"Each message must be at most {settings.max_message_chars} characters."
        )
    if len(body.mentions) > settings.max_mentions:
        raise InvalidInputError(f"At most {settings.max_mentions} mentions are allowed.")
    return body


@router.post("/chat")
async def chat(
    request: Request,
    body: Annotated[ChatRequest, Depends(validated_chat_request)],
    container: ContainerDep,
) -> StreamingResponse:
    await ensure_repo_ready(container.repo_registry, body.repo_id)
    events = container.chat_pipeline.run(
        body.repo_id, body.messages, request_id_var.get(), body.mentions
    )
    # Prime the stream: an AppError raised before the first event (input guard, retrieval) is a
    # proper HTTP error; after that the status is already 200 and errors become `error` events.
    first = await anext(events, None)
    return StreamingResponse(
        sse_frames(first, events),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
