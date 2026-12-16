from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import pytest
from google.genai import errors as genai_errors

from app.core.errors import (
    LLMBadRequestError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from app.llm.interfaces import LLMUsage, TextDelta
from app.llm.providers.gemini import (
    GeminiProvider,
    extract_usage,
    map_error,
    parse_retry_after,
    to_contents,
)
from app.schemas.chat import ChatMessage


def api_error(code: int, status: str, details: list[dict[str, Any]] | None = None, msg: str = "x"):  # type: ignore[no-untyped-def]
    body = {"error": {"code": code, "status": status, "message": msg, "details": details or []}}
    cls = genai_errors.ClientError if code < 500 else genai_errors.ServerError
    return cls(code, body)


RETRY_INFO = {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "34s"}
DAILY = {
    "@type": "type.googleapis.com/google.rpc.QuotaFailure",
    "violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}],
}


def test_429_maps_to_rate_limit_with_retry_delay() -> None:
    mapped = map_error(api_error(429, "RESOURCE_EXHAUSTED", [RETRY_INFO]))
    assert isinstance(mapped, LLMRateLimitError)
    assert mapped.retry_after == 34 and not mapped.daily


def test_429_daily_quota_is_flagged() -> None:
    mapped = map_error(api_error(429, "RESOURCE_EXHAUSTED", [DAILY]))
    assert isinstance(mapped, LLMRateLimitError) and mapped.daily


def test_retry_after_falls_back_to_message_text() -> None:
    exc = api_error(429, "RESOURCE_EXHAUSTED", msg="Please retry in 12.5s.")
    assert parse_retry_after(exc) == 12.5


def test_429_without_hints_has_no_retry_after() -> None:
    mapped = map_error(api_error(429, "RESOURCE_EXHAUSTED"))
    assert isinstance(mapped, LLMRateLimitError) and mapped.retry_after is None


@pytest.mark.parametrize(
    ("code", "status", "expected"),
    [
        (500, "INTERNAL", LLMUnavailableError),
        (503, "UNAVAILABLE", LLMUnavailableError),
        (504, "DEADLINE_EXCEEDED", LLMTimeoutError),
        (401, "UNAUTHENTICATED", LLMUnavailableError),
        (403, "PERMISSION_DENIED", LLMUnavailableError),
        (400, "INVALID_ARGUMENT", LLMBadRequestError),
    ],
)
def test_http_errors_map_to_typed_errors(code: int, status: str, expected: type) -> None:
    assert type(map_error(api_error(code, status))) is expected


def test_timeout_and_connection_errors_are_mapped() -> None:
    assert isinstance(map_error(TimeoutError()), LLMTimeoutError)
    assert isinstance(map_error(ConnectionError()), LLMUnavailableError)


def test_usage_extracted_from_metadata_including_thoughts() -> None:
    metadata = SimpleNamespace(
        prompt_token_count=120, candidates_token_count=30, thoughts_token_count=5
    )
    assert extract_usage(metadata, fallback_chars=(0, 0)) == LLMUsage(120, 35)


def test_usage_is_estimated_when_metadata_missing() -> None:
    assert extract_usage(None, fallback_chars=(400, 80)) == LLMUsage(100, 20, estimated=True)


def test_roles_are_mapped_to_gemini_roles() -> None:
    contents = to_contents(
        [ChatMessage(role="user", content="a"), ChatMessage(role="assistant", content="b")]
    )
    assert [c.role for c in contents] == ["user", "model"]


class FakeModels:
    def __init__(self, chunks: list[Any], error: Exception | None = None) -> None:
        self.chunks, self.error, self.kwargs = chunks, error, {}

    async def generate_content_stream(self, **kwargs: Any) -> AsyncIterator[Any]:
        self.kwargs = kwargs
        if self.error:
            raise self.error

        async def gen() -> AsyncIterator[Any]:
            for chunk in self.chunks:
                yield chunk

        return gen()


def provider(models: FakeModels) -> GeminiProvider:
    client = SimpleNamespace(aio=SimpleNamespace(models=models))
    return GeminiProvider("gem-1", lambda: client, 5)  # type: ignore[arg-type,return-value]


MESSAGES = [ChatMessage(role="user", content="hello")]


async def test_stream_yields_deltas_then_exact_usage() -> None:
    usage = SimpleNamespace(
        prompt_token_count=7, candidates_token_count=3, thoughts_token_count=None
    )
    models = FakeModels(
        [
            SimpleNamespace(text="Hel", usage_metadata=None),
            SimpleNamespace(text="lo", usage_metadata=usage),
        ]
    )
    events = [e async for e in provider(models).stream("sys", MESSAGES, max_output_tokens=99)]
    assert events == [TextDelta("Hel"), TextDelta("lo"), LLMUsage(7, 3)]
    assert models.kwargs["model"] == "gem-1"
    assert models.kwargs["config"].max_output_tokens == 99
    assert models.kwargs["config"].system_instruction == "sys"


async def test_stream_without_usage_metadata_is_estimated() -> None:
    models = FakeModels([SimpleNamespace(text="abcdefgh", usage_metadata=None)])
    events = [e async for e in provider(models).stream("sys!", MESSAGES, max_output_tokens=9)]
    assert events[-1] == LLMUsage(2, 2, estimated=True)


async def test_stream_maps_sdk_errors_before_first_token() -> None:
    models = FakeModels([], error=api_error(429, "RESOURCE_EXHAUSTED", [RETRY_INFO]))
    with pytest.raises(LLMRateLimitError) as err:
        [e async for e in provider(models).stream("s", MESSAGES, max_output_tokens=9)]
    assert err.value.retry_after == 34


async def test_missing_api_key_fails_at_call_time_not_startup() -> None:
    from app.core.config import Settings
    from app.llm.providers.gemini import build_client

    with pytest.raises(LLMUnavailableError):
        build_client(Settings(_env_file=None))  # type: ignore[call-arg]


def test_unexpected_error_is_logged_with_stack_before_mapping(
    caplog: pytest.LogCaptureFixture,
) -> None:
    boom = RuntimeError("programming error")
    with caplog.at_level("ERROR", logger="app.llm.providers.gemini"):
        mapped = map_error(boom)
    assert isinstance(mapped, LLMUnavailableError)
    [record] = caplog.records
    assert record.exc_info is not None and record.exc_info[1] is boom


def test_expected_transport_errors_are_not_logged_as_unexpected(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level("ERROR", logger="app.llm.providers.gemini"):
        map_error(ConnectionError())
    assert caplog.records == []
