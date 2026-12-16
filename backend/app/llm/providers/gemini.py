"""Gemini adapter (google-genai, async streaming).

The router owns retries and fallback, so the SDK's own retries are left off and every failure is
mapped to a typed ``LLMError``."""

import logging
import re
from collections.abc import AsyncIterator, Callable, Sequence
from typing import Any

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from app.core.config import ModelSpec, Settings
from app.core.errors import (
    LLMBadRequestError,
    LLMError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from app.llm.interfaces import LLMProvider, LLMUsage, ProviderFactory, TextDelta, providers
from app.schemas.chat import ChatMessage
from app.usage.steps import CHARS_PER_TOKEN

logger = logging.getLogger(__name__)

_RETRY_DELAY = re.compile(r"(\d+(?:\.\d+)?)s")
_RETRY_IN_MESSAGE = re.compile(r"retry in (\d+(?:\.\d+)?)s", re.IGNORECASE)


def _error_details(exc: genai_errors.APIError) -> list[dict[str, Any]]:
    details = exc.details
    if isinstance(details, dict):
        inner = details.get("error", details)
        items = inner.get("details", []) if isinstance(inner, dict) else []
        return [item for item in items if isinstance(item, dict)]
    return []


def parse_retry_after(exc: genai_errors.APIError) -> float | None:
    """Seconds from RetryInfo.retryDelay (``"34s"``), else from a 'retry in 34.5s' message."""
    for item in _error_details(exc):
        if str(item.get("@type", "")).endswith("RetryInfo"):
            match = _RETRY_DELAY.fullmatch(str(item.get("retryDelay", "")))
            if match:
                return float(match.group(1))
    match = _RETRY_IN_MESSAGE.search(exc.message or "")
    return float(match.group(1)) if match else None


def is_daily_quota(exc: genai_errors.APIError) -> bool:
    for item in _error_details(exc):
        for violation in item.get("violations", []) or []:
            if isinstance(violation, dict) and "PerDay" in str(violation.get("quotaId", "")):
                return True
    return False


def map_error(exc: Exception) -> LLMError:
    """Translate an SDK/transport exception into a typed app error."""
    if isinstance(exc, LLMError):
        return exc
    if isinstance(exc, genai_errors.APIError):
        if exc.code == 429 or exc.status == "RESOURCE_EXHAUSTED":
            return LLMRateLimitError(retry_after=parse_retry_after(exc), daily=is_daily_quota(exc))
        if exc.code == 408 or exc.code == 504:
            return LLMTimeoutError()
        if exc.code in (401, 403, 404) or exc.code >= 500:
            return LLMUnavailableError()
        return LLMBadRequestError()
    if isinstance(exc, httpx.TimeoutException | TimeoutError):
        return LLMTimeoutError()
    if isinstance(exc, httpx.TransportError | ConnectionError):
        return LLMUnavailableError()
    # Not an SDK/transport failure: likely a programming error. Map it so the router can fall
    # back, but keep the stack in the logs.
    logger.error("unexpected error from Gemini call", exc_info=exc)
    return LLMUnavailableError()


def to_contents(messages: Sequence[ChatMessage]) -> list[types.Content]:
    return [
        types.Content(
            role="model" if message.role == "assistant" else "user",
            parts=[types.Part(text=message.content)],
        )
        for message in messages
    ]


def _count(value: object) -> int:
    return value if isinstance(value, int) else 0


def extract_usage(metadata: object, *, fallback_chars: tuple[int, int]) -> LLMUsage:
    """Exact usage from Gemini ``usage_metadata`` (thinking tokens count as output);
    estimated from character counts when the stream carried none."""
    if metadata is None:
        in_chars, out_chars = fallback_chars
        return LLMUsage(in_chars // CHARS_PER_TOKEN, out_chars // CHARS_PER_TOKEN, estimated=True)
    output = _count(getattr(metadata, "candidates_token_count", None)) + _count(
        getattr(metadata, "thoughts_token_count", None)
    )
    return LLMUsage(_count(getattr(metadata, "prompt_token_count", None)), output)


class GeminiProvider:
    def __init__(
        self, model: str, get_client: Callable[[], genai.Client], timeout_seconds: float
    ) -> None:
        self._model = model
        self._get_client = get_client
        self._timeout_seconds = timeout_seconds

    @property
    def model(self) -> str:
        return self._model

    async def stream(
        self, system: str, messages: Sequence[ChatMessage], *, max_output_tokens: int
    ) -> AsyncIterator[TextDelta | LLMUsage]:
        try:
            client = self._get_client()
            response = await client.aio.models.generate_content_stream(
                model=self._model,
                contents=to_contents(messages),
                config=types.GenerateContentConfig(
                    system_instruction=system, max_output_tokens=max_output_tokens
                ),
            )
            metadata: object = None
            out_chars = 0
            async for chunk in response:
                if chunk.usage_metadata is not None:
                    metadata = chunk.usage_metadata
                text = chunk.text
                if text:
                    out_chars += len(text)
                    yield TextDelta(text)
        except Exception as exc:
            raise map_error(exc) from exc
        in_chars = len(system) + sum(len(m.content) for m in messages)
        yield extract_usage(metadata, fallback_chars=(in_chars, out_chars))


def build_client(settings: Settings) -> genai.Client:
    if settings.gemini_api_key is None or not settings.gemini_api_key.get_secret_value():
        raise LLMUnavailableError("The language model is not configured (missing API key).")
    return genai.Client(
        api_key=settings.gemini_api_key.get_secret_value(),
        http_options=types.HttpOptions(timeout=int(settings.llm_timeout_seconds * 1000)),
    )


@providers.register("gemini")
def build_gemini(container: Any) -> ProviderFactory:
    settings: Settings = container.settings
    clients: list[genai.Client] = []

    def get_client() -> genai.Client:
        if not clients:
            clients.append(build_client(settings))
        return clients[0]

    def factory(spec: ModelSpec) -> LLMProvider:
        return GeminiProvider(spec.model, get_client, settings.llm_timeout_seconds)

    return factory
