import json
from uuid import UUID, uuid4

from app.core.errors import LLMRateLimitError
from app.generation.context import ContextLimits
from app.generation.interfaces import PromptSet
from app.generation.pipelines.langgraph import LangGraphPipeline, PipelineDeps
from app.generation.rewriters.none import PassthroughRewriter
from app.guardrails.input_guards.length import check_length
from app.schemas.chat import (
    DoneEvent,
    ErrorEvent,
    Source,
    SourcesEvent,
    TokenEvent,
    UsageEvent,
    UsageSummary,
)
from app.schemas.repo import Repo
from app.usage.stores.memory import MemoryUsageStore
from tests.integration.api.conftest import RouterPipeline, router_for
from tests.unit.api.conftest import FakePipeline, Fixture
from tests.unit.generation.fakes import FakeLLM, FakeRetriever, make_chunk, scored
from tests.unit.llm.conftest import FakeProvider, ok

SOURCE = Source(n=1, path="a.py", start_line=1, end_line=3, snippet="x", language="python")


def body(repo_id: object, *contents: str) -> dict[str, object]:
    roles = ["user", "assistant"]
    messages = [{"role": roles[i % 2], "content": c} for i, c in enumerate(contents)]
    return {"repo_id": str(repo_id), "messages": messages}


def test_chat_streams_exact_frames_in_order(fx: Fixture) -> None:
    repo = fx.registry.add("ready")
    usage = UsageSummary(request_id="r")
    fx.use_pipeline(
        FakePipeline(
            [
                SourcesEvent(sources=[SOURCE]),
                TokenEvent(text="Hi [1]"),
                UsageEvent(usage=usage),
                DoneEvent(usage=usage, timings_ms={"total": 5}),
            ]
        )
    )
    response = fx.client().post(
        "/api/chat", json=body(repo.id, "hello"), headers={"X-Request-ID": "req-7"}
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-accel-buffering"] == "no"
    usage_json = '{"request_id":"r","steps":[],"total":{"input":0,"output":0,"total":0}}'
    source_json = json.dumps(SOURCE.model_dump(), separators=(",", ":"))
    assert response.text == (
        f'event: sources\ndata: {{"sources":[{source_json}]}}\n\n'
        'event: token\ndata: {"text":"Hi [1]"}\n\n'
        f'event: usage\ndata: {{"usage":{usage_json}}}\n\n'
        f'event: done\ndata: {{"usage":{usage_json},'
        '"timings_ms":{"total":5},"refused":false}\n\n'
    )
    [(repo_id, messages, request_id)] = fx.pipeline.calls
    assert repo_id == repo.id and messages[0].content == "hello" and request_id == "req-7"


def test_mid_stream_unexpected_error_becomes_error_frame(fx: Fixture) -> None:
    repo = fx.registry.add("ready")
    fx.use_pipeline(FakePipeline([SourcesEvent(sources=[]), RuntimeError("secret internals")]))
    response = fx.client().post("/api/chat", json=body(repo.id, "hello"))
    assert response.status_code == 200
    frames = response.text.strip().split("\n\n")
    assert frames[0].startswith("event: sources")
    assert frames[-1].startswith("event: error")
    assert json.loads(frames[-1].split("data: ")[1])["code"] == "internal_error"
    assert "secret" not in response.text


def test_mid_stream_rate_limit_becomes_error_frame_with_retry_after(fx: Fixture) -> None:
    repo = fx.registry.add("ready")
    fx.use_pipeline(
        FakePipeline(
            [SourcesEvent(sources=[]), LLMRateLimitError("All models are busy", retry_after=42)]
        )
    )
    response = fx.client().post("/api/chat", json=body(repo.id, "hello"))
    last = response.text.strip().split("\n\n")[-1]
    assert json.loads(last.split("data: ")[1]) == ErrorEvent(
        code="llm_rate_limited", message="All models are busy", retry_after=42
    ).model_dump(exclude={"type"})


def test_failure_before_first_event_is_a_proper_http_error(fx: Fixture) -> None:
    repo = fx.registry.add("ready")
    fx.use_pipeline(FakePipeline([LLMRateLimitError("busy", retry_after=10)]))
    response = fx.client().post("/api/chat", json=body(repo.id, "hello"))
    assert response.status_code == 429
    assert response.json() == {"error": {"code": "llm_rate_limited", "message": "busy"}}


def test_chat_unknown_repo_is_404(fx: Fixture) -> None:
    response = fx.client().post("/api/chat", json=body(uuid4(), "hello"))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_chat_on_repo_not_ready_is_409(fx: Fixture) -> None:
    repo = fx.registry.add("embedding")
    response = fx.client().post("/api/chat", json=body(repo.id, "hello"))
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "repo_not_ready"


def test_too_many_messages_is_422_invalid_input(fx: Fixture) -> None:
    repo = fx.registry.add("ready")
    response = fx.client().post("/api/chat", json=body(repo.id, "a", "b", "c", "d", "e"))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_input"


def test_too_long_message_is_422_invalid_input(fx: Fixture) -> None:
    repo = fx.registry.add("ready")
    response = fx.client().post("/api/chat", json=body(repo.id, "x" * 51))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_input"


def test_last_message_must_be_from_user(fx: Fixture) -> None:
    repo = fx.registry.add("ready")
    response = fx.client().post("/api/chat", json=body(repo.id, "a", "b"))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_input"


def test_chat_end_to_end_through_router_falls_back_to_second_model(fx: Fixture) -> None:
    repo = fx.registry.add("ready")
    router = router_for(
        fx, FakeProvider("m1", [LLMRateLimitError()]), FakeProvider("m2", ok("answer"))
    )
    fx.use_pipeline(RouterPipeline(router))  # type: ignore[arg-type]
    response = fx.client().post("/api/chat", json=body(repo.id, "hello"))
    assert response.status_code == 200
    assert 'event: token\ndata: {"text":"answer"}' in response.text
    assert response.text.rstrip().endswith('"refused":false}')


def test_chat_with_every_model_cooling_ends_with_rate_limit_error_frame(fx: Fixture) -> None:
    repo = fx.registry.add("ready")
    router = router_for(fx, FakeProvider("m1", [LLMRateLimitError(retry_after=90)]))
    fx.use_pipeline(RouterPipeline(router))  # type: ignore[arg-type]
    response = fx.client().post("/api/chat", json=body(repo.id, "hello"))
    last = response.text.strip().split("\n\n")[-1]
    data = json.loads(last.split("data: ")[1])
    assert last.startswith("event: error")
    assert data["code"] == "llm_rate_limited" and 89 < data["retry_after"] <= 90


def real_pipeline(fx: Fixture, retriever: FakeRetriever, answer: FakeLLM) -> LangGraphPipeline:
    async def get_repo(repo_id: UUID) -> Repo | None:
        return await fx.registry.get(repo_id)

    prompts = PromptSet(
        version="t",
        answer_system="S",
        answer_user_template="{sources}\n\nQuestion: {question}",
        rewrite_system="R",
        rewrite_user_template="{conversation}\n{question}",
        refusal_text="NOPE",
    )
    pipeline = LangGraphPipeline(
        PipelineDeps(
            retriever=retriever,
            rewriter=PassthroughRewriter(),
            answer_llm=answer,
            prompt_set=prompts,
            input_guards=[lambda q: check_length(q, max_chars=fx.settings.max_message_chars)],
            output_guards=[],
            usage_store=MemoryUsageStore(),
            get_repo=get_repo,
            top_k=4,
            limits=ContextLimits(history_turns=3, token_budget=4000, max_snippet_chars=4000),
        )
    )
    fx.container.with_overrides(chat_pipeline=pipeline)
    return pipeline


def test_real_pipeline_input_guard_rejection_is_http_422(fx: Fixture) -> None:
    repo = fx.registry.add("ready")
    retriever = FakeRetriever([])
    real_pipeline(fx, retriever, FakeLLM(["unused"]))
    response = fx.client().post("/api/chat", json=body(repo.id, "x" * 51))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_input"
    assert response.headers["content-type"].startswith("application/json")
    assert retriever.calls == []


def test_real_pipeline_retrieval_rate_limit_is_http_429_with_retry_after(fx: Fixture) -> None:
    class Busy(FakeRetriever):
        async def retrieve(self, *args: object, **kwargs: object) -> list:  # type: ignore[override]
            raise LLMRateLimitError("busy", retry_after=7)

    repo = fx.registry.add("ready")
    real_pipeline(fx, Busy([]), FakeLLM(["unused"]))
    response = fx.client().post("/api/chat", json=body(repo.id, "hello"))
    assert response.status_code == 429
    assert response.headers["retry-after"] == "7"
    assert response.json()["error"]["code"] == "llm_rate_limited"


def test_real_pipeline_failure_after_sources_is_an_error_frame(fx: Fixture) -> None:
    repo = fx.registry.add("ready")
    chunk = make_chunk(repo.id)
    answer = FakeLLM(error=LLMRateLimitError("busy", retry_after=3))
    real_pipeline(fx, FakeRetriever([scored(chunk)]), answer)
    response = fx.client().post("/api/chat", json=body(repo.id, "hello"))
    assert response.status_code == 200
    frames = response.text.strip().split("\n\n")
    assert frames[0].startswith("event: sources") and frames[-1].startswith("event: error")
