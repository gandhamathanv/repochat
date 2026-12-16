"""Context assembly: retrieved chunks -> numbered ``Source``s and the answer prompt.

Budget (``context_token_budget``, estimated as chars/4) covers system prompt + history +
sources + question. The question and system prompt always go in; history keeps the last
``history_turns`` turns and at most half of what remains (oldest dropped first); sources fill
the rest in rank order — the lowest-ranked are dropped first and a single long snippet is
truncated. Only sources that made it into the prompt are returned, so ``[n]`` always refers to
something the model actually saw. Retrieved text is delimited by <source> tags and never placed
in the system prompt (it is untrusted)."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from html import escape

from app.generation.interfaces import PromptSet
from app.schemas.chat import ChatMessage, Source
from app.schemas.chunk import ScoredChunk
from app.schemas.repo import Repo
from app.usage.steps import CHARS_PER_TOKEN, estimate_tokens

TRUNCATION_MARK = "\n… [truncated]"
SNIPPET_ELLIPSIS = "…"
# Any opening or closing <source ...> tag, however cased or spaced, inside untrusted content.
_SOURCE_TAG = re.compile(r"(?i)<\s*(/?)\s*source\b")
# A chunker may prefix content with a location comment such as "# path: app/main.py".
_HEADER = re.compile(r"^\s*(#|//|--|/\*|;|<!--)\s*path:.*(\r?\n|$)")


@dataclass(frozen=True)
class ContextLimits:
    history_turns: int
    token_budget: int
    max_snippet_chars: int  # cap on the snippet sent to the client (and so on the prompt copy)


@dataclass(frozen=True)
class AnswerPrompt:
    system: str
    messages: list[ChatMessage]
    sources: list[Source]


def strip_header(content: str) -> str:
    return _HEADER.sub("", content, count=1)


def blob_url(repo: Repo | None, path: str, sha: str | None = None) -> str | None:
    """Commit-pinned GitHub link to a file, or None (zip repo, unknown commit, synthetic path)."""
    commit = sha or (repo.commit_sha if repo else None)
    if repo is None or repo.source != "github" or not repo.url or not commit:
        return None
    if path.startswith("<"):  # synthetic paths such as "<repo>" (file tree fact) have no file
        return None
    return f"{repo.url.rstrip('/')}/blob/{commit}/{path}"


def source_url(repo: Repo | None, path: str, start: int, end: int, sha: str | None) -> str | None:
    url = blob_url(repo, path, sha)
    return f"{url}#L{start}-L{end}" if url else None


def cap_snippet(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return text[: max_chars - len(SNIPPET_ELLIPSIS)] + SNIPPET_ELLIPSIS


def to_sources(
    chunks: Sequence[ScoredChunk], repo: Repo | None, max_snippet_chars: int
) -> list[Source]:
    sources: list[Source] = []
    for n, scored in enumerate(chunks, start=1):
        c = scored.chunk
        sources.append(
            Source(
                n=n,
                path=c.path,
                start_line=c.start_line,
                end_line=c.end_line,
                symbol=c.symbol,
                language=c.language,
                kind=c.kind,
                snippet=cap_snippet(strip_header(c.content), max_snippet_chars),
                url=source_url(repo, c.path, c.start_line, c.end_line, c.commit_sha),
            )
        )
    return sources


def source_block(source: Source, max_chars: int) -> str:
    body = source.snippet
    if len(body) > max_chars:
        body = body[: max(max_chars - len(TRUNCATION_MARK), 0)] + TRUNCATION_MARK
    attrs = (
        f'n="{source.n}" path="{escape(source.path)}" lines="{source.start_line}-{source.end_line}"'
    )
    if source.symbol:
        attrs += f' symbol="{escape(source.symbol)}"'
    # Neutralise source tags inside the (untrusted) content so it can neither end the block early
    # nor fake another source.
    body = _SOURCE_TAG.sub(r"&lt;\1source", body)
    return f"<source {attrs}>\n{body}\n</source>"


def select_history(
    history: Sequence[ChatMessage], turns: int, budget_tokens: int
) -> list[ChatMessage]:
    """Last ``turns`` user/assistant turns that fit in ``budget_tokens`` (oldest dropped)."""
    recent = list(history[-turns * 2 :]) if turns > 0 else []
    kept: list[ChatMessage] = []
    used = 0
    for message in reversed(recent):
        cost = estimate_tokens(message.content)
        if used + cost > budget_tokens:
            break
        kept.append(message)
        used += cost
    kept.reverse()
    # Gemini-style APIs expect the conversation to start with a user turn.
    while kept and kept[0].role != "user":
        kept.pop(0)
    return kept


def select_sources(sources: Sequence[Source], budget_tokens: int) -> list[tuple[Source, str]]:
    """Rank-ordered (source, rendered block) pairs within budget; renumbered 1..k."""
    budget_chars = budget_tokens * CHARS_PER_TOKEN
    per_source_cap = max(budget_chars // 2, 1)
    picked: list[tuple[Source, str]] = []
    used = 0
    for source in sources:
        if not source.snippet.strip():
            continue  # nothing to show or cite (e.g. an empty __init__.py)
        renumbered = source.model_copy(update={"n": len(picked) + 1})
        block = source_block(renumbered, min(per_source_cap, budget_chars - used))
        if used + len(block) > budget_chars:
            break
        picked.append((renumbered, block))
        used += len(block) + 2
    return picked


def build_user_turn(template: str, blocks: Sequence[str], question: str) -> str:
    return template.format(sources="\n\n".join(blocks), question=question)


def assemble_prompt(
    prompts: PromptSet,
    messages: Sequence[ChatMessage],
    sources: Sequence[Source],
    limits: ContextLimits,
) -> AnswerPrompt:
    question = messages[-1].content
    template = prompts.answer_user_template
    system = prompts.answer_system
    fixed = estimate_tokens(system) + estimate_tokens(build_user_turn(template, [], question))
    remaining = max(limits.token_budget - fixed, 0)
    history = select_history(messages[:-1], limits.history_turns, remaining // 2)
    remaining -= sum(estimate_tokens(m.content) for m in history)
    picked = select_sources(sources, remaining)
    user_turn = build_user_turn(template, [block for _, block in picked], question)
    return AnswerPrompt(
        system=system,
        messages=[*history, ChatMessage(role="user", content=user_turn)],
        sources=[s for s, _ in picked],
    )
