import io
import zipfile
from pathlib import Path
from uuid import uuid4

from tests.unit.api.conftest import Fixture


def make_zip(payload_bytes: int = 10) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
        archive.writestr("a.py", "x" * payload_bytes)
    return buffer.getvalue()


def test_create_from_github_url_starts_ingest(fx: Fixture) -> None:
    response = fx.client().post("/api/repos", json={"url": "https://github.com/pallets/flask.git"})
    assert response.status_code == 202
    body = response.json()
    assert body["name"] == "pallets/flask"
    assert body["source"] == "github" and body["status"] == "queued"
    [(repo_id, source)] = fx.ingest.started
    assert str(repo_id) == body["id"]
    assert (source.kind, source.url) == ("github", "https://github.com/pallets/flask")


def test_create_rejects_non_github_url(fx: Fixture) -> None:
    response = fx.client().post("/api/repos", json={"url": "https://evil.example/o/r"})
    assert response.status_code == 422
    assert fx.ingest.started == []


def test_list_and_get_repo(fx: Fixture) -> None:
    repo = fx.registry.add("ready")
    client = fx.client()
    assert [r["id"] for r in client.get("/api/repos").json()] == [str(repo.id)]
    assert client.get(f"/api/repos/{repo.id}").json()["status"] == "ready"


def test_get_unknown_repo_is_404(fx: Fixture) -> None:
    response = fx.client().get(f"/api/repos/{uuid4()}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_delete_repo_returns_204_then_404(fx: Fixture) -> None:
    repo = fx.registry.add("ready")
    client = fx.client()
    assert client.delete(f"/api/repos/{repo.id}").status_code == 204
    assert client.delete(f"/api/repos/{repo.id}").status_code == 404


def test_upload_zip_saves_file_and_starts_ingest(fx: Fixture, tmp_path: Path) -> None:
    response = fx.client().post(
        "/api/repos/upload",
        files={"file": ("my-project.zip", make_zip(), "application/zip")},
    )
    assert response.status_code == 202
    body = response.json()
    assert body["name"] == "my-project" and body["source"] == "zip"
    saved = tmp_path / "uploads" / f"{body['id']}.zip"
    assert saved.read_bytes() == make_zip()
    [(_, source)] = fx.ingest.started
    assert (source.kind, source.zip_path) == ("zip", str(saved))
    assert list((tmp_path / "uploads").glob("*.part")) == []


def test_upload_uses_name_field_when_given(fx: Fixture) -> None:
    response = fx.client().post(
        "/api/repos/upload",
        data={"name": "Custom"},
        files={"file": ("x.zip", make_zip(), "application/zip")},
    )
    assert response.json()["name"] == "Custom"


def test_upload_over_limit_is_413_and_leaves_no_file(fx: Fixture, tmp_path: Path) -> None:
    response = fx.client().post(
        "/api/repos/upload",
        files={"file": ("big.zip", make_zip(2 * 1024 * 1024), "application/zip")},
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "upload_too_large"
    # Rejected by the upload guard before the handler runs, so the dir may not even exist.
    uploads = tmp_path / "uploads"
    assert not uploads.exists() or list(uploads.iterdir()) == []
    assert fx.ingest.started == [] and fx.registry.repos == {}


def test_upload_requires_zip_extension(fx: Fixture) -> None:
    response = fx.client().post(
        "/api/repos/upload", files={"file": ("a.tar.gz", make_zip(), "application/gzip")}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_input"


def test_upload_rejects_non_zip_content(fx: Fixture, tmp_path: Path) -> None:
    response = fx.client().post(
        "/api/repos/upload", files={"file": ("a.zip", b"not a zip at all", "application/zip")}
    )
    assert response.status_code == 422
    assert list((tmp_path / "uploads").iterdir()) == []
