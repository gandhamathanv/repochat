from uuid import UUID

import pytest
from pydantic import ValidationError

from app.schemas.chat import ChatRequest, DoneEvent, Mention
from app.schemas.repo import FileContent, RepoFile
from tests.integration.api.test_chat_sse import body
from tests.unit.api.conftest import FakePipeline, Fixture


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("api/tokens.py", "api/tokens.py"),
        ("./api//tokens.py", "api/tokens.py"),
        ("api/", "api"),
        ("api\\models\\user.py", "api/models/user.py"),
        ("  src/app  ", "src/app"),
    ],
)
def test_mention_path_is_normalized(raw: str, expected: str) -> None:
    assert Mention(kind="file", path=raw).path == expected


@pytest.mark.parametrize(
    "raw", ["../etc/passwd", "a/../../b", "/etc/passwd", "a\x00b", "", "  ", "./", "a" * 501]
)
def test_mention_rejects_traversal_absolute_nul_and_empty(raw: str) -> None:
    with pytest.raises(ValidationError):
        Mention(kind="file", path=raw)


def test_mention_rejects_unknown_kind() -> None:
    with pytest.raises(ValidationError):
        Mention.model_validate({"kind": "symlink", "path": "a"})


def test_chat_request_defaults_to_no_mentions_and_dedupes() -> None:
    request = ChatRequest.model_validate(
        {
            "repo_id": "7a5e1c1e-0000-4000-8000-000000000000",
            "messages": [{"role": "user", "content": "hi"}],
            "mentions": [
                {"kind": "file", "path": "a.py"},
                {"kind": "file", "path": "./a.py"},
            ],
        }
    )
    assert request.mentions == [Mention(kind="file", path="a.py")]


def test_chat_passes_mentions_to_the_pipeline(fx: Fixture) -> None:
    repo = fx.registry.add("ready")
    fx.use_pipeline(FakePipeline([DoneEvent()]))
    mentions = [{"kind": "file", "path": "api/tokens.py"}, {"kind": "folder", "path": "api/"}]
    response = fx.client().post("/api/chat", json={**body(repo.id, "hi"), "mentions": mentions})
    assert response.status_code == 200
    assert fx.pipeline.mentions_seen == [
        [Mention(kind="file", path="api/tokens.py"), Mention(kind="folder", path="api")]
    ]


def test_chat_without_mentions_passes_an_empty_list(fx: Fixture) -> None:
    repo = fx.registry.add("ready")
    fx.use_pipeline(FakePipeline([DoneEvent()]))
    assert fx.client().post("/api/chat", json=body(repo.id, "hi")).status_code == 200
    assert fx.pipeline.mentions_seen == [[]]


def test_chat_rejects_too_many_mentions(fx: Fixture) -> None:
    repo = fx.registry.add("ready")
    mentions = [{"kind": "file", "path": f"f{i}.py"} for i in range(fx.settings.max_mentions + 1)]
    response = fx.client().post("/api/chat", json={**body(repo.id, "hi"), "mentions": mentions})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_input"
    assert fx.pipeline.mentions_seen == []


def test_chat_rejects_path_traversal_mention(fx: Fixture) -> None:
    repo = fx.registry.add("ready")
    mentions = [{"kind": "file", "path": "../secret"}]
    response = fx.client().post("/api/chat", json={**body(repo.id, "hi"), "mentions": mentions})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_input"


def test_list_files_returns_indexed_files(fx: Fixture) -> None:
    repo = fx.registry.add("ready")
    fx.repo_files.files = [RepoFile(path="api/tokens.py", language="python", chunk_count=3)]
    response = fx.client().get(f"/api/repos/{repo.id}/files")
    assert response.status_code == 200
    assert response.json() == {
        "files": [{"path": "api/tokens.py", "language": "python", "chunk_count": 3}]
    }


def test_list_files_unknown_repo_is_404(fx: Fixture) -> None:
    response = fx.client().get("/api/repos/7a5e1c1e-0000-4000-8000-000000000000/files")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_list_files_repo_not_ready_is_409(fx: Fixture) -> None:
    repo = fx.registry.add("embedding")
    response = fx.client().get(f"/api/repos/{repo.id}/files")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "repo_not_ready"


def stored_file(fx: Fixture, repo_id: UUID, path: str = "api/tokens.py") -> None:
    fx.repo_files.contents[repo_id] = {
        path: FileContent(path=path, language="python", line_count=2, content="a = 1\nb = 2\n")
    }


def test_file_content_returns_stored_file_with_commit_pinned_url(fx: Fixture) -> None:
    repo = fx.registry.add("ready").model_copy(
        update={"url": "https://github.com/o/r", "commit_sha": "abc123"}
    )
    fx.registry.repos[repo.id] = repo
    stored_file(fx, repo.id)
    response = fx.client().get(
        f"/api/repos/{repo.id}/files/content", params={"path": "./api//tokens.py"}
    )
    assert response.status_code == 200
    assert response.json() == {
        "path": "api/tokens.py",
        "language": "python",
        "line_count": 2,
        "content": "a = 1\nb = 2\n",
        "url": "https://github.com/o/r/blob/abc123/api/tokens.py",
    }


def test_file_content_unknown_path_is_404_file_not_found(fx: Fixture) -> None:
    repo = fx.registry.add("ready")
    response = fx.client().get(f"/api/repos/{repo.id}/files/content", params={"path": "nope.py"})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "file_not_found"


def test_file_content_unknown_repo_is_404(fx: Fixture) -> None:
    response = fx.client().get(
        "/api/repos/7a5e1c1e-0000-4000-8000-000000000000/files/content", params={"path": "a.py"}
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_file_content_repo_not_ready_is_409(fx: Fixture) -> None:
    repo = fx.registry.add("embedding")
    response = fx.client().get(f"/api/repos/{repo.id}/files/content", params={"path": "a.py"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "repo_not_ready"


@pytest.mark.parametrize("path", ["../secret", "/etc/passwd", "a/../../b", "a\x00b", "", "./"])
def test_file_content_rejects_bad_paths_with_422(fx: Fixture, path: str) -> None:
    repo = fx.registry.add("ready")
    response = fx.client().get(f"/api/repos/{repo.id}/files/content", params={"path": path})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_input"


def test_file_content_requires_path(fx: Fixture) -> None:
    repo = fx.registry.add("ready")
    assert fx.client().get(f"/api/repos/{repo.id}/files/content").status_code == 422
