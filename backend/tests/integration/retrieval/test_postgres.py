import math
from uuid import UUID, uuid4

import pytest

from app.retrieval.interfaces import KEYWORD_ALL_WORDS, KEYWORD_ANY_TERM
from app.retrieval.keyword_indexes.postgres_fts import PostgresFullTextIndex
from app.retrieval.repo_facts_sources.postgres import PostgresRepoFacts
from app.retrieval.vector_stores.pgvector import PgVectorStore
from app.schemas.chat import Attempt, UsageStep
from app.schemas.chunk import Chunk
from app.schemas.repo import FileContent
from app.storage.db import Database
from app.storage.repo_files.postgres import PostgresRepoFiles
from app.usage.stores.postgres import PostgresUsageStore
from tests.unit.generation.fakes import make_chunk

pytestmark = pytest.mark.db


def _unit(dim: int, hot: int) -> list[float]:
    v = [0.0] * dim
    v[hot] = 1.0
    return v


def _mixed(dim: int, a: int, b: int) -> list[float]:
    v = [0.0] * dim
    v[a] = v[b] = 1 / math.sqrt(2)
    return v


def _chunks(repo_id: UUID) -> list[Chunk]:
    return [
        make_chunk(
            repo_id,
            "app/users.py",
            "def get_user_by_id(user_id):\n    return db.find(user_id)\n",
            symbol="get_user_by_id",
            start=10,
            end=11,
            commit_sha="sha1",
        ),
        make_chunk(
            repo_id,
            "app/main.py",
            "class AppFactory:\n    def createApp(self): ...\n",
            symbol="AppFactory.createApp",
        ),
        make_chunk(
            repo_id,
            "routes",
            "GET /api/users -> app/users.py:list_users\nPOST /api/users -> create_user",
            kind="repo_fact",
            symbol="routes",
        ),
    ]


async def test_pgvector_replace_query_delete(db: Database, dim: int, repo_id: UUID) -> None:
    store = PgVectorStore(db, dim)
    chunks = _chunks(repo_id)
    await store.replace(repo_id, chunks, [_unit(dim, 0), _unit(dim, 1), _unit(dim, 2)])

    hits = await store.query(repo_id, _mixed(dim, 0, 1), 2)
    assert {h.chunk.path for h in hits} == {"app/users.py", "app/main.py"}
    assert hits[0].score == pytest.approx(1 / math.sqrt(2), abs=1e-4)
    assert hits[0].retriever == "vector"
    top = (await store.query(repo_id, _unit(dim, 0), 1))[0]
    assert top.chunk == chunks[0]
    assert top.score == pytest.approx(1.0, abs=1e-4)

    # replace is a full swap, not an append
    await store.replace(repo_id, chunks[:1], [_unit(dim, 0)])
    assert len(await store.query(repo_id, _unit(dim, 0), 10)) == 1

    await store.delete(repo_id)
    assert await store.query(repo_id, _unit(dim, 0), 10) == []


async def test_pgvector_replace_rejects_wrong_dimension(
    db: Database, dim: int, repo_id: UUID
) -> None:
    with pytest.raises(ValueError, match="dimensions"):
        await PgVectorStore(db, dim).replace(repo_id, _chunks(repo_id)[:1], [[1.0, 0.0]])


async def _seed(db: Database, dim: int, repo_id: UUID) -> None:
    await PgVectorStore(db, dim).replace(
        repo_id, _chunks(repo_id), [_unit(dim, 0), _unit(dim, 1), _unit(dim, 2)]
    )


async def test_fts_matches_split_identifiers_and_paths(
    db: Database, dim: int, repo_id: UUID
) -> None:
    await _seed(db, dim, repo_id)
    fts = PostgresFullTextIndex(db)
    camel = await fts.query(repo_id, "where is getUserById?", 5)
    assert camel[0].chunk.path == "app/users.py"
    assert camel[0].retriever == "keyword"
    snake = await fts.query(repo_id, "createApp", 5)
    assert snake[0].chunk.path == "app/main.py"
    path = await fts.query(repo_id, "what handles /api/users", 5)
    assert path[0].chunk.path == "routes"


async def test_fts_falls_back_to_any_term_when_no_chunk_has_every_word(
    db: Database, dim: int, repo_id: UUID
) -> None:
    await _seed(db, dim, repo_id)
    fts = PostgresFullTextIndex(db)
    strict = await fts.query(repo_id, "getUserById user_id", 5)
    assert strict[0].retriever == KEYWORD_ALL_WORDS
    assert len({h.chunk.id for h in strict}) == len(strict)
    assert all(h.retriever == KEYWORD_ANY_TERM for h in strict[1:])
    loose = await fts.query(repo_id, "getUserById AppFactory", 5)
    assert {"app/users.py", "app/main.py"} <= {h.chunk.path for h in loose}
    assert {h.retriever for h in loose} == {KEYWORD_ANY_TERM}


async def test_fts_special_characters_are_safe(db: Database, dim: int, repo_id: UUID) -> None:
    await _seed(db, dim, repo_id)
    fts = PostgresFullTextIndex(db)
    assert isinstance(await fts.query(repo_id, "o'brien & !x :* \\ | ( ) <-> users", 5), list)
    assert await fts.query(repo_id, "?? the", 5) == []


async def test_fts_is_scoped_to_repo(db: Database, dim: int, repo_id: UUID) -> None:
    await _seed(db, dim, repo_id)
    assert await PostgresFullTextIndex(db).query(uuid4(), "get_user_by_id", 5) == []


async def test_repo_facts_returns_only_facts(db: Database, dim: int, repo_id: UUID) -> None:
    await _seed(db, dim, repo_id)
    facts = await PostgresRepoFacts(db)(repo_id, "what endpoints are there", "endpoints", 3)
    assert [f.chunk.kind for f in facts] == ["repo_fact"]
    assert facts[0].chunk.symbol == "routes"


async def test_postgres_usage_flush_and_report(db: Database, repo_id: UUID) -> None:
    store = PostgresUsageStore(db)
    tracker = store.new_tracker("req-a", repo_id)
    tracker.record(
        UsageStep(
            step="rewrite",
            model="lite",
            input_tokens=10,
            output_tokens=5,
            latency_ms=12,
            attempts=[Attempt(model="lite", outcome="ok")],
        )
    )
    tracker.record(UsageStep(step="answer", model="flash", input_tokens=100, output_tokens=50))
    await tracker.flush()
    await tracker.flush()  # no duplicate rows
    other = store.new_tracker("req-b", repo_id)
    other.record(
        UsageStep(step="answer", model="flash", input_tokens=1, output_tokens=1, estimated=True)
    )
    await other.flush()

    report = await store.report(repo_id, None)
    assert report.requests == 2
    assert (report.input_tokens, report.output_tokens, report.total_tokens) == (111, 56, 167)
    assert report.by_step == {"rewrite": 15, "answer": 152}
    assert report.by_model == {"lite": 15, "flash": 152}

    async with db.connection() as conn:
        cur = await conn.execute(
            "SELECT attempts FROM llm_usage WHERE request_id = 'req-a' AND step = 'rewrite'"
            " AND repo_id = %s",
            (repo_id,),
        )
        row = await cur.fetchone()
    assert row is not None
    assert row["attempts"] == [{"model": "lite", "outcome": "ok"}]  # type: ignore[call-overload]


async def _store_files(db: Database, dim: int, repo_id: UUID) -> None:
    paths = [
        "api/tokens.py",
        "api/users.py",
        "api_v2/x.py",
        "api%/odd.py",
        "api_/under.py",
        "main.py",
    ]
    chunks = [make_chunk(repo_id, p, f"# {p}") for p in paths]
    chunks.append(make_chunk(repo_id, "api/tokens.py", "# more", start=5, end=6))
    chunks.append(make_chunk(repo_id, "routes", "GET /x", kind="repo_fact", symbol="routes"))
    chunks.append(make_chunk(repo_id, "README.md", "# Readme", kind="repo_fact", symbol="readme"))
    vectors = [_unit(dim, i) for i in range(len(chunks))]
    await PgVectorStore(db, dim).replace(repo_id, chunks, vectors)
    stored = [*paths, "README.md"]
    await PostgresRepoFiles(db).replace_contents(
        repo_id, [FileContent(path=p, line_count=1, content=f"# {p}\n") for p in stored]
    )


async def test_repo_files_list_shows_stored_files_and_counts_chunks(
    db: Database, dim: int, repo_id: UUID
) -> None:
    await _store_files(db, dim, repo_id)
    files = await PostgresRepoFiles(db).list_files(repo_id)
    by_path = {f.path: f for f in files}
    assert "routes" not in by_path  # synthetic fact path: no stored content
    assert by_path["README.md"].chunk_count == 1  # fact-only file is still listed
    assert by_path["api/tokens.py"].chunk_count == 2
    assert by_path["main.py"].chunk_count == 1


async def test_repo_files_chunks_for_files_ranked_by_cosine(
    db: Database, dim: int, repo_id: UUID
) -> None:
    await _store_files(db, dim, repo_id)
    result = await PostgresRepoFiles(db).chunks_for(
        repo_id, ["api/tokens.py", "main.py"], [], _unit(dim, 5), 5
    )
    assert [r.chunk.path for r in result][0] == "main.py"
    assert {r.chunk.path for r in result} == {"api/tokens.py", "main.py"}
    assert result[0].score >= result[-1].score


async def test_repo_files_folder_prefix_is_literal_not_a_like_pattern(
    db: Database, dim: int, repo_id: UUID
) -> None:
    await _store_files(db, dim, repo_id)
    files = PostgresRepoFiles(db)
    api = await files.chunks_for(repo_id, [], ["api/"], _unit(dim, 0), 10)
    assert {r.chunk.path for r in api} == {"api/tokens.py", "api/users.py"}
    percent = await files.chunks_for(repo_id, [], ["api%/"], _unit(dim, 0), 10)
    assert {r.chunk.path for r in percent} == {"api%/odd.py"}
    underscore = await files.chunks_for(repo_id, [], ["api_/"], _unit(dim, 0), 10)
    assert {r.chunk.path for r in underscore} == {"api_/under.py"}


async def test_repo_files_chunks_for_respects_limit_and_pins_fact_only_files(
    db: Database, dim: int, repo_id: UUID
) -> None:
    await _store_files(db, dim, repo_id)
    files = PostgresRepoFiles(db)
    assert len(await files.chunks_for(repo_id, [], ["api/"], _unit(dim, 0), 1)) == 1
    readme = await files.chunks_for(repo_id, ["README.md"], [], _unit(dim, 0), 5)
    assert [r.chunk.path for r in readme] == ["README.md"]
    assert await files.chunks_for(repo_id, [], [], _unit(dim, 0), 5) == []


async def test_repo_files_every_mentioned_target_is_represented_before_the_best_of_one(
    db: Database, dim: int, repo_id: UUID
) -> None:
    near = [make_chunk(repo_id, "near.py", f"# near {i}", start=i + 1, end=i + 1) for i in range(3)]
    far = make_chunk(repo_id, "far.py", "# far")
    nested = make_chunk(repo_id, "pkg/inner.py", "# inner")
    vectors = [_unit(dim, 0), _unit(dim, 0), _unit(dim, 0), _unit(dim, 7), _unit(dim, 0)]
    await PgVectorStore(db, dim).replace(repo_id, [*near, far, nested], vectors)
    files = PostgresRepoFiles(db)

    result = await files.chunks_for(repo_id, ["near.py", "far.py"], ["pkg/"], _unit(dim, 0), 3)
    assert {r.chunk.path for r in result} == {"near.py", "far.py", "pkg/inner.py"}

    assert len(await files.chunks_for(repo_id, ["near.py"], ["near"], _unit(dim, 0), 10)) == 3
    ids = [
        r.chunk.id
        for r in await files.chunks_for(repo_id, ["pkg/inner.py"], ["pkg/"], _unit(dim, 0), 10)
    ]
    assert len(ids) == len(set(ids)) == 1


async def test_repo_files_contents_replace_get_and_cascade(db: Database, repo_id: UUID) -> None:
    files = PostgresRepoFiles(db)
    first = [
        FileContent(path="a.py", language="python", line_count=2, content="x = 1\ny = 2\n"),
        FileContent(path="b.txt", line_count=0, content=""),
    ]
    await files.replace_contents(repo_id, first)
    assert await files.get_content(repo_id, "a.py") == first[0]
    assert await files.get_content(repo_id, "b.txt") == first[1]
    assert await files.get_content(repo_id, "missing.py") is None
    assert await files.get_content(uuid4(), "a.py") is None

    second = [FileContent(path="a.py", language="python", line_count=1, content="z = 3\n")]
    await files.replace_contents(repo_id, second)
    assert await files.get_content(repo_id, "a.py") == second[0]
    assert await files.get_content(repo_id, "b.txt") is None

    async with db.connection() as conn:
        await conn.execute("DELETE FROM repos WHERE id = %s", (repo_id,))
        cur = await conn.execute(
            "SELECT count(*) AS n FROM file_contents WHERE repo_id = %s", (repo_id,)
        )
        row = await cur.fetchone()
    assert row is not None and row["n"] == 0
