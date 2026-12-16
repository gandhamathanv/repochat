from app.core.errors import LLMRateLimitError
from app.generation.interfaces import PromptSet
from app.generation.rewriters.llm import LLMRewriter, clean_query
from app.generation.rewriters.none import PassthroughRewriter
from app.schemas.chat import ChatMessage
from app.usage.context import use_tracker
from app.usage.tracker import RecordingTracker
from tests.unit.generation.fakes import FakeLLM

PROMPTS = PromptSet(
    version="t",
    answer_system="A",
    answer_user_template="{sources}{question}",
    rewrite_system="R",
    rewrite_user_template="C<{conversation}> Q<{question}>",
    refusal_text="no",
)
FOLLOW_UP = [
    ChatMessage(role="user", content="Where is UserService?"),
    ChatMessage(role="assistant", content="In app/users.py [1]"),
    ChatMessage(role="user", content="where is it called?"),
]


def _rewriter(llm: FakeLLM) -> LLMRewriter:
    return LLMRewriter(llm, PROMPTS, history_turns=3, max_query_chars=200)


async def test_llm_rewriter_first_turn_returns_question_without_call() -> None:
    llm = FakeLLM(["ignored"])
    result = await _rewriter(llm).rewrite([ChatMessage(role="user", content="How does X work?")])
    assert result == "How does X work?"
    assert llm.calls == []


async def test_llm_rewriter_follow_up_calls_llm_and_records_usage() -> None:
    llm = FakeLLM(['"Where is UserService', ' called?"\n'], model="lite")
    tracker = RecordingTracker("req")
    with use_tracker(tracker):
        result = await _rewriter(llm).rewrite(FOLLOW_UP)
    assert result == "Where is UserService called?"
    system, messages, step = llm.calls[0]
    assert (system, step) == ("R", "rewrite")
    assert messages[0].content == (
        "C<user: Where is UserService?\nassistant: In app/users.py [1]> Q<where is it called?>"
    )
    assert [(s.step, s.model, s.input_tokens) for s in tracker.steps] == [("rewrite", "lite", 100)]


async def test_llm_rewriter_falls_back_to_question_on_llm_error() -> None:
    llm = FakeLLM(error=LLMRateLimitError(retry_after=3))
    tracker = RecordingTracker("req")
    with use_tracker(tracker):
        result = await _rewriter(llm).rewrite(FOLLOW_UP)
    assert result == "where is it called?"
    assert tracker.steps == []


async def test_llm_rewriter_empty_output_falls_back() -> None:
    assert await _rewriter(FakeLLM(["  "])).rewrite(FOLLOW_UP) == "where is it called?"


def test_clean_query_first_line_stripped_and_limited() -> None:
    assert clean_query("\n  `abc def`  \nexplanation", 5) == "abc d"


async def test_passthrough_rewriter_returns_last_user_message() -> None:
    assert await PassthroughRewriter().rewrite(FOLLOW_UP) == "where is it called?"
