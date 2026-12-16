"""Build a safe Postgres ``to_tsquery`` string from a natural-language question about code.

Identifiers are kept whole and also split (camelCase / snake_case) so ``getUserById`` matches
both the token ``getuserbyid`` and ``get``/``user``; path-like terms (``/api/users``,
``app/main.py``) are kept as one token because Postgres' parser emits path tokens.

Two query shapes:
- ``any`` (default): every term OR'ed, so ranking (``ts_rank_cd``) decides order.
- ``all``: every word of the question must match, where a word matches either as a whole
  identifier or by all of its split parts (``'getuserbyid' | ('get' & 'user' & 'id')``), because
  the 'simple' parser splits ``get_user_by_id`` into parts but keeps ``createApp`` whole.

Every term is quoted and stripped of tsquery operators, so user input can never produce a syntax
error."""

import re
from typing import Literal

TsqueryMode = Literal["any", "all"]

_TOKEN = re.compile(r"[A-Za-z0-9_./-]+")
_CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+")
_MIN_TERM_LEN = 2

# Question words that would match almost every chunk with the 'simple' (no stopwords) config.
STOPWORDS = frozenset(
    [
        "a",
        "an",
        "the",
        "and",
        "or",
        "of",
        "to",
        "in",
        "on",
        "for",
        "from",
        "by",
        "with",
        "at",
        "as",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "it",
        "its",
        "this",
        "that",
        "these",
        "those",
        "what",
        "which",
        "who",
        "whom",
        "where",
        "when",
        "why",
        "how",
        "does",
        "do",
        "did",
        "can",
        "could",
        "should",
        "would",
        "will",
        "shall",
        "may",
        "might",
        "there",
        "here",
        "i",
        "you",
        "we",
        "they",
        "me",
        "my",
        "our",
        "your",
        "their",
        "show",
        "tell",
        "list",
        "find",
        "give",
        "explain",
        "about",
        "into",
        "implemented",
        "defined",
        "used",
        "use",
        "uses",
        "work",
        "works",
        "using",
        "code",
        "repo",
        "repository",
        "file",
        "files",
        "function",
        "functions",
        "class",
    ]
)


def _split_identifier(word: str) -> list[str]:
    parts: list[str] = []
    for piece in re.split(r"[_\-.]+", word):
        parts.extend(_CAMEL.findall(piece))
    return [p.lower() for p in parts]


def _searchable(term: str) -> bool:
    return len(term) >= _MIN_TERM_LEN and term not in STOPWORDS


def query_terms(text: str) -> list[str]:
    """Distinct lowercase search terms in first-seen order."""
    terms: list[str] = []
    for raw in _TOKEN.findall(text):
        word = raw.strip(".-")
        if not word:
            continue
        candidates = [word.lower()]
        if "/" not in word:
            candidates.extend(_split_identifier(word))
        for term in candidates:
            if _searchable(term) and term not in terms:
                terms.append(term)
    return terms


def _clean(term: str) -> str:
    return term.replace("\\", "").replace("'", "")


def _quote(term: str) -> str:
    return f"'{_clean(term)}'"


def _join(clauses: list[str], operator: str) -> str:
    if len(clauses) == 1:
        return clauses[0]
    return "(" + f" {operator} ".join(clauses) + ")"


def _word_clause(raw: str) -> str:
    """One word of the question: the whole identifier, or all of its split parts."""
    word = raw.strip(".-")
    whole = word.lower()
    parts = [] if "/" in word else list(dict.fromkeys(_split_identifier(word)))
    alternatives = [_quote(whole)] if _searchable(whole) and _clean(whole) else []
    kept_parts = [_quote(p) for p in parts if _searchable(p) and _clean(p)]
    if kept_parts and parts != [whole]:
        alternatives.append(_join(kept_parts, "&"))
    return _join(alternatives, "|") if alternatives else ""


def _all_words_tsquery(text: str, extra_terms: tuple[str, ...]) -> str:
    clauses: list[str] = []
    for raw in _TOKEN.findall(text):
        clause = _word_clause(raw)
        if clause and clause not in clauses:
            clauses.append(clause)
    for term in extra_terms:
        quoted = _quote(term)
        if _clean(term) and quoted not in clauses:
            clauses.append(quoted)
    return " & ".join(clauses)


def build_tsquery(text: str, extra_terms: tuple[str, ...] = (), mode: TsqueryMode = "any") -> str:
    """Query for ``to_tsquery('simple', %s)``; empty string when there is nothing to search.

    ``any`` ORs every term; ``all`` requires every word (see module docstring)."""
    if mode == "all":
        return _all_words_tsquery(text, extra_terms)
    terms = query_terms(text)
    for term in extra_terms:
        if term not in terms:
            terms.append(term)
    return " | ".join(_quote(t) for t in terms if _clean(t))
