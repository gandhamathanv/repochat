from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, cast
from uuid import uuid4

from app.retrieval.interfaces import KEYWORD_ALL_WORDS, KEYWORD_ANY_TERM
from app.retrieval.keyword_indexes.postgres_fts import PostgresFullTextIndex
from app.storage.db import Database
from tests.unit.generation.fakes import make_chunk

REPO = uuid4()


class _Cursor:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    async def fetchall(self) -> list[dict[str, Any]]:
        return self._rows


class _Conn:
    def __init__(self, db: "_ScriptedDb") -> None:
        self._db = db

    async def execute(self, query: object, params: dict[str, Any]) -> _Cursor:
        self._db.queries.append(params["q"])
        return _Cursor(self._db.results.pop(0))


class _ScriptedDb:
    """Returns one scripted row list per executed query and records each tsquery string."""

    def __init__(self, *results: list[dict[str, Any]]) -> None:
        self.results = list(results)
        self.queries: list[str] = []

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[_Conn]:
        yield _Conn(self)


def _row(score: float = 0.5) -> dict[str, Any]:
    return make_chunk(REPO).model_dump() | {"score": score}


def _index(db: _ScriptedDb) -> PostgresFullTextIndex:
    return PostgresFullTextIndex(cast(Database, db))


async def test_fts_all_words_match_keeps_its_label_when_top_up_finds_nothing() -> None:
    db = _ScriptedDb([_row()], [])
    hits = await _index(db).query(REPO, "refresh token", 5)
    assert db.queries == ["'refresh' & 'token'", "'refresh' | 'token'"]
    assert [h.retriever for h in hits] == [KEYWORD_ALL_WORDS]


async def test_fts_falls_back_to_any_term_when_all_words_match_nothing() -> None:
    db = _ScriptedDb([], [_row()])
    hits = await _index(db).query(REPO, "refresh token", 5)
    assert db.queries == ["'refresh' & 'token'", "'refresh' | 'token'"]
    assert [h.retriever for h in hits] == [KEYWORD_ANY_TERM]


def _row_for(path: str) -> dict[str, Any]:
    return make_chunk(REPO, path=path).model_dump() | {"score": 0.5}


async def test_fts_tops_up_strong_hits_with_any_term_hits() -> None:
    strong, weak = _row_for("a.py"), _row_for("b.py")
    db = _ScriptedDb([strong], [strong, weak])
    hits = await _index(db).query(REPO, "refresh token", 5)
    assert db.queries == ["'refresh' & 'token'", "'refresh' | 'token'"]
    assert [h.chunk.path for h in hits] == ["a.py", "b.py"]
    assert [h.retriever for h in hits] == [KEYWORD_ALL_WORDS, KEYWORD_ANY_TERM]


async def test_fts_no_top_up_when_strong_hits_fill_k() -> None:
    db = _ScriptedDb([_row_for("a.py"), _row_for("b.py")])
    hits = await _index(db).query(REPO, "refresh token", 2)
    assert len(db.queries) == 1
    assert [h.retriever for h in hits] == [KEYWORD_ALL_WORDS] * 2


async def test_fts_top_up_never_duplicates_or_exceeds_k() -> None:
    a, b, c = _row_for("a.py"), _row_for("b.py"), _row_for("c.py")
    db = _ScriptedDb([a], [a, b, c])
    hits = await _index(db).query(REPO, "refresh token", 3)
    assert [h.chunk.path for h in hits] == ["a.py", "b.py", "c.py"]
    assert len({h.chunk.id for h in hits}) == 3


async def test_fts_single_term_runs_one_query() -> None:
    db = _ScriptedDb([])
    assert await _index(db).query(REPO, "refresh", 5) == []
    assert db.queries == ["'refresh'"]


async def test_fts_nothing_searchable_runs_no_query() -> None:
    db = _ScriptedDb()
    assert await _index(db).query(REPO, "?? the", 5) == []
    assert db.queries == []
