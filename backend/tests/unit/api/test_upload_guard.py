from collections.abc import Iterator
from pathlib import Path

from tests.unit.api.conftest import Fixture
from tests.unit.api.test_repos import make_zip

MB = 1024 * 1024


def test_upload_without_csrf_header_is_403(fx: Fixture) -> None:
    response = fx.client(csrf_header=False).post(
        "/api/repos/upload", files={"file": ("a.zip", make_zip(), "application/zip")}
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
    assert fx.ingest.started == [] and fx.registry.repos == {}


def test_upload_with_empty_csrf_header_is_403(fx: Fixture) -> None:
    response = fx.client(csrf_header=False).post(
        "/api/repos/upload",
        headers={"X-Requested-With": ""},
        files={"file": ("a.zip", make_zip(), "application/zip")},
    )
    assert response.status_code == 403


def test_csrf_header_not_required_on_other_routes(fx: Fixture) -> None:
    assert fx.client(csrf_header=False).get("/api/repos").status_code == 200


def test_cors_preflight_allows_the_csrf_header(fx: Fixture) -> None:
    origin = fx.settings.cors_origins[0]
    response = fx.client(csrf_header=False).options(
        "/api/repos/upload",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "x-requested-with",
        },
    )
    assert response.status_code == 200
    assert "x-requested-with" in response.headers["access-control-allow-headers"].lower()


def test_declared_content_length_over_limit_is_413_before_parsing(
    fx: Fixture, tmp_path: Path
) -> None:
    response = fx.client().post(
        "/api/repos/upload",
        content=b"x",
        headers={"Content-Length": str(3 * MB), "Content-Type": "multipart/form-data; boundary=b"},
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "upload_too_large"
    assert not (tmp_path / "uploads").exists()


def test_chunked_body_over_limit_is_413(fx: Fixture, tmp_path: Path) -> None:
    def body() -> Iterator[bytes]:  # no Content-Length: sent chunked
        yield b'--b\r\nContent-Disposition: form-data; name="file"; filename="a.zip"\r\n\r\n'
        for _ in range(4):
            yield b"PK\x03\x04" + b"0" * MB

    response = fx.client().post(
        "/api/repos/upload",
        content=body(),
        headers={"Content-Type": "multipart/form-data; boundary=b"},
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "upload_too_large"
    assert fx.registry.repos == {}


def test_upload_within_limit_still_works(fx: Fixture) -> None:
    response = fx.client().post(
        "/api/repos/upload", files={"file": ("a.zip", make_zip(), "application/zip")}
    )
    assert response.status_code == 202
