"""Chat flow as a LangGraph ``StateGraph`` (flow only: every node calls our own parts).

    guard_input -> rewrite -> route_intent -> retrieve -> generate | refuse -> finalize

Nodes push ``ChatEvent``s through LangGraph's custom stream writer, and ``run`` re-yields them
(``stream_mode="custom"``), so the wire order is decided by the graph itself:
``sources`` -> (rewrite ``usage``) -> ``token``* -> answer ``usage`` -> ``done``.

Failures: an ``AppError`` raised before the first event (input-guard rejection, retrieval or other
setup failure) is re-raised from ``run`` so the API can answer with a proper HTTP status; after
the first event the stream is already open, so a failure ends it with one ``error`` event.

Citations: tokens are streamed as they arrive, so invalid ``[n]`` markers cannot be pulled back
from the client. The output guards run on the finished answer; the number of invalid markers is
logged (and the client applies the same rule when rendering). Usage is flushed in ``finally``."""

from __future__ import annotations

import logging
import time
from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
from contextlib import aclosing
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, TypedDict
from uuid import UUID

import anyio
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph

from app.core.errors import AppError, InvalidInputError, LLMRateLimitError
from app.generation.context import AnswerPrompt, ContextLimits, assemble_prompt, to_sources
from app.generation.interfaces import ChatPipeline, PromptSet, QueryRewriter, pipelines
from app.generation.messages import last_user_message
from app.guardrails.citations import cited_numbers, invalid_citations
from app.guardrails.interfaces import InputGuard, OutputGuard
from app.llm.interfaces import LLMClient
from app.retrieval.intent import classify_intent
from app.retrieval.interfaces import QueryIntent, Retriever
from app.schemas.chat import (
    ChatEvent,
    ChatMessage,
    DoneEvent,
    ErrorEvent,
    Mention,
    Source,
    SourcesEvent,
    TokenEvent,
    UsageEvent,
)
from app.schemas.repo import Repo
from app.usage.context import use_tracker
from app.usage.interfaces import UsageStore, UsageTracker
from app.usage.steps import UsageStepBuilder, estimate_tokens

if TYPE_CHECKING:
    from app.container import Container

logger = logging.getLogger(__name__)

ANSWER_STEP = "answer"


class ChatState(TypedDict, total=False):
    repo_id: UUID
    messages: list[ChatMessage]
    mentions: list[Mention]
    request_id: str
    tracker: UsageTracker
    started: float
    question: str
    query: str
    intent: QueryIntent
    sources: list[Source]
    prompt: AnswerPrompt | None
    answer: str
    refused: bool
    timings: dict[str, int]
    flags: list[str]


@dataclass(frozen=True)
class PipelineDeps:
    retriever: Retriever
    rewriter: QueryRewriter
    answer_llm: LLMClient
    prompt_set: PromptSet
    input_guards: Sequence[InputGuard]
    output_guards: Sequence[OutputGuard]
    usage_store: UsageStore
    get_repo: Callable[[UUID], Awaitable[Repo | None]]
    top_k: int
    limits: ContextLimits


def _ms_since(start: float) -> int:
    return round((time.perf_counter() - start) * 1000)


def _emit(event: ChatEvent) -> None:
    get_stream_writer()(event)


class _Nodes:
    def __init__(self, deps: PipelineDeps) -> None:
        self.d = deps

    async def guard_input(self, state: ChatState) -> ChatState:
        question = last_user_message(state["messages"])
        flags: list[str] = []
        for guard in self.d.input_guards:
            result = guard(question)
            flags.extend(result.flags)
            if not result.allowed:
                logger.info("input rejected", extra={"reason": result.reason})
                raise InvalidInputError(result.reason or "The question is invalid.")
        if flags:
            logger.warning("input guard flags", extra={"flags": flags})
        return {"question": question, "flags": flags}

    async def rewrite(self, state: ChatState) -> ChatState:
        start = time.perf_counter()
        with use_tracker(state["tracker"]):
            query = await self.d.rewriter.rewrite(state["messages"])
        return {"query": query, "timings": {**state["timings"], "rewrite": _ms_since(start)}}

    async def route_intent(self, state: ChatState) -> ChatState:
        return {"intent": classify_intent(state["query"])}

    async def retrieve(self, state: ChatState) -> ChatState:
        start = time.perf_counter()
        chunks = await self.d.retriever.retrieve(
            state["repo_id"], state["query"], self.d.top_k, state["intent"], state["mentions"]
        )
        prompt: AnswerPrompt | None = None
        if chunks:
            repo = await self.d.get_repo(state["repo_id"])
            prompt = assemble_prompt(
                self.d.prompt_set,
                state["messages"],
                to_sources(chunks, repo, self.d.limits.max_snippet_chars),
                self.d.limits,
            )
        sources = prompt.sources if prompt else []
        _emit(SourcesEvent(sources=sources))
        if state["tracker"].summary().steps:  # the rewrite call's usage, held until now
            _emit(UsageEvent(usage=state["tracker"].summary()))
        return {
            "sources": sources,
            "prompt": prompt if sources else None,
            "refused": not sources,
            "timings": {**state["timings"], "retrieve": _ms_since(start)},
        }

    async def generate(self, state: ChatState) -> ChatState:
        start = time.perf_counter()
        prompt = state["prompt"]
        if prompt is None:
            raise RuntimeError("generate reached without a prompt")
        builder = UsageStepBuilder(
            step=ANSWER_STEP,
            input_tokens_estimate=estimate_tokens(prompt.system)
            + sum(estimate_tokens(m.content) for m in prompt.messages),
        )
        try:
            async for event in self.d.answer_llm.stream(
                prompt.system, prompt.messages, step=ANSWER_STEP
            ):
                text = builder.feed(event)
                if text:
                    _emit(TokenEvent(text=text))
        finally:
            # Also on client abort / mid-stream failure: the tokens were spent either way.
            summary = state["tracker"].record(builder.build())
        _emit(UsageEvent(usage=summary))
        answer = self._check_output(builder.text, prompt.sources)
        return {"answer": answer, "timings": {**state["timings"], "generate": _ms_since(start)}}

    def _check_output(self, raw: str, sources: Sequence[Source]) -> str:
        answer = raw
        for guard in self.d.output_guards:
            answer = guard(answer, sources)
        invalid = invalid_citations(raw, (s.n for s in sources))
        cited = cited_numbers(answer)
        if invalid or not cited:
            logger.warning(
                "answer citation issues",
                extra={"invalid_citations": invalid, "valid_citations": len(cited)},
            )
        return answer

    async def refuse(self, state: ChatState) -> ChatState:
        _emit(TokenEvent(text=self.d.prompt_set.refusal_text))
        return {"answer": self.d.prompt_set.refusal_text, "refused": True}

    async def finalize(self, state: ChatState) -> ChatState:
        timings = {**state["timings"], "total": _ms_since(state["started"])}
        usage = state["tracker"].summary()
        _emit(DoneEvent(usage=usage, timings_ms=timings, refused=state.get("refused", False)))
        logger.info(
            "chat trace",
            extra={
                "prompt_version": self.d.prompt_set.version,
                "intent": state.get("intent"),
                "query": state.get("query", "")[:200],
                "sources": [f"{s.path}:{s.start_line}-{s.end_line}" for s in state["sources"]],
                "refused": state.get("refused", False),
                "flags": state.get("flags", []),
                "input_tokens": usage.total.input,
                "output_tokens": usage.total.output,
                "timings_ms": timings,
            },
        )
        return {"timings": timings}


def _after_retrieve(state: ChatState) -> Literal["generate", "refuse"]:
    return "refuse" if state.get("refused") else "generate"


def build_graph(deps: PipelineDeps) -> Any:
    nodes = _Nodes(deps)
    graph = StateGraph(ChatState)
    graph.add_node("guard_input", nodes.guard_input)
    graph.add_node("rewrite", nodes.rewrite)
    graph.add_node("route_intent", nodes.route_intent)
    graph.add_node("retrieve", nodes.retrieve)
    graph.add_node("generate", nodes.generate)
    graph.add_node("refuse", nodes.refuse)
    graph.add_node("finalize", nodes.finalize)
    graph.add_edge(START, "guard_input")
    graph.add_edge("guard_input", "rewrite")
    graph.add_edge("rewrite", "route_intent")
    graph.add_edge("route_intent", "retrieve")
    graph.add_conditional_edges("retrieve", _after_retrieve, ["generate", "refuse"])
    graph.add_edge("generate", "finalize")
    graph.add_edge("refuse", "finalize")
    graph.add_edge("finalize", END)
    return graph.compile()


def _error_event(exc: AppError) -> ErrorEvent:
    retry_after = exc.retry_after if isinstance(exc, LLMRateLimitError) else None
    return ErrorEvent(code=exc.code, message=exc.message, retry_after=retry_after)


class LangGraphPipeline:
    def __init__(self, deps: PipelineDeps) -> None:
        self._deps = deps
        self._graph = build_graph(deps)

    def mermaid(self) -> str:
        return str(self._graph.get_graph().draw_mermaid())

    async def run(
        self,
        repo_id: UUID,
        messages: Sequence[ChatMessage],
        request_id: str,
        mentions: Sequence[Mention] = (),
    ) -> AsyncGenerator[ChatEvent]:
        tracker = self._deps.usage_store.new_tracker(request_id, repo_id)
        state: ChatState = {
            "repo_id": repo_id,
            "messages": list(messages),
            "mentions": list(mentions),
            "request_id": request_id,
            "tracker": tracker,
            "started": time.perf_counter(),
            "timings": {},
            "sources": [],
            "flags": [],
        }
        emitted = False
        try:
            # Closing the graph stream (not just dropping it) cancels a running node and waits for
            # its ``finally`` blocks, so every step is recorded before the flush below.
            async with aclosing(self._graph.astream(state, stream_mode="custom")) as stream:
                async for event in stream:
                    emitted = True
                    yield event
        except AppError as exc:
            logger.warning("chat failed", extra={"code": exc.code, "error": str(exc)})
            if not emitted:
                raise
            yield _error_event(exc)
        except Exception:
            logger.exception("chat failed unexpectedly")
            yield ErrorEvent(code="internal_error", message=AppError.safe_message)
        finally:
            await _flush(tracker)


async def _flush(tracker: UsageTracker) -> None:
    # Shielded: a client disconnect cancels this task, and the flush must still complete.
    with anyio.CancelScope(shield=True):
        try:
            await tracker.flush()
        except Exception:
            # Losing a usage row must not turn an answered request into an error; it is logged.
            logger.exception("usage flush failed")


@pipelines.register("langgraph")
def build(container: Container) -> ChatPipeline:
    s = container.settings

    async def get_repo(repo_id: UUID) -> Repo | None:
        return await container.repo_registry.get(repo_id)

    return LangGraphPipeline(
        PipelineDeps(
            retriever=container.retriever,
            rewriter=container.query_rewriter,
            answer_llm=container.answer_llm,
            prompt_set=container.prompt_set,
            input_guards=container.input_guards,
            output_guards=container.output_guards,
            usage_store=container.usage_store,
            get_repo=get_repo,
            top_k=s.top_k,
            limits=ContextLimits(
                history_turns=s.history_turns,
                token_budget=s.context_token_budget,
                max_snippet_chars=s.max_snippet_chars,
            ),
        )
    )
