import pytest
from fastapi import HTTPException

from app.api import readiness
from app.core.errors import LLMRateLimitError
from tests.unit.api.conftest import Fixture


def test_health_ok_and_request_id_header(fx: Fixture) -> None:
    response = fx.client().get("/health", headers={"X-Request-ID": "abc"})
    assert response.json() == {"status": "ok"}
    assert response.headers["X-Request-ID"] == "abc"


def test_cors_allows_configured_origin_and_delete(fx: Fixture) -> None:
    response = fx.client().options(
        "/api/repos/x",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "DELETE"},
    )
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "DELETE" in response.headers["access-control-allow-methods"]


def test_unknown_route_uses_unified_error_body(fx: Fixture) -> None:
    response = fx.client().get("/nope")
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found", "message": "Not Found"}}


def test_validation_error_uses_unified_body(fx: Fixture) -> None:
    response = fx.client().post("/api/repos", json={"url": "not-a-url"})
    body = response.json()
    assert response.status_code == 422
    assert set(body) == {"error"}
    assert body["error"]["code"] == "invalid_input"
    assert "url" in body["error"]["message"]


def test_http_exception_uses_unified_body(fx: Fixture) -> None:
    @fx.app.get("/teapot")
    async def teapot() -> None:
        raise HTTPException(status_code=418, detail="short and stout")

    response = fx.client().get("/teapot")
    assert response.status_code == 418
    assert response.json() == {"error": {"code": "http_error", "message": "short and stout"}}


def test_unhandled_error_is_500_without_leaking_details(fx: Fixture) -> None:
    @fx.app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("secret internals")

    response = fx.client().get("/boom")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "secret" not in response.text


def test_rate_limit_error_sets_retry_after_header(fx: Fixture) -> None:
    @fx.app.get("/limited")
    async def limited() -> None:
        raise LLMRateLimitError("All models are busy, try again in 42 s", retry_after=41.6)

    response = fx.client().get("/limited")
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "llm_rate_limited"
    assert response.headers["Retry-After"] == "42"


@pytest.fixture
def healthy_db(monkeypatch: pytest.MonkeyPatch) -> None:
    async def applied(_db: object) -> set[str]:
        return {path.name for path in readiness.migration_files()}

    async def dim(_db: object) -> int:
        return 768

    monkeypatch.setattr(readiness, "applied_migrations", applied)
    monkeypatch.setattr(readiness, "vector_dim_in_db", dim)


def test_ready_reports_all_checks_when_healthy(fx: Fixture, healthy_db: None) -> None:
    fx.app.state.warmup.status = "ready"
    response = fx.client().get("/ready")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {
            "database": True,
            "migrations": True,
            "vector_dim": True,
            "embedding_model": True,
            "llm_key": True,
        },
    }


def test_ready_is_503_while_embedder_warms_up(fx: Fixture, healthy_db: None) -> None:
    response = fx.client().get("/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["embedding_model"] is False


def test_ready_is_503_when_database_unreachable(fx: Fixture) -> None:
    fx.db.reachable = False
    fx.app.state.warmup.status = "ready"
    response = fx.client().get("/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["database"] is False


def test_ready_is_503_on_vector_dim_mismatch(
    fx: Fixture, healthy_db: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def wrong_dim(_db: object) -> int:
        return 384

    monkeypatch.setattr(readiness, "vector_dim_in_db", wrong_dim)
    fx.app.state.warmup.status = "ready"
    response = fx.client().get("/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["vector_dim"] is False


def test_ready_is_503_without_llm_key(fx: Fixture, healthy_db: None) -> None:
    fx.settings.gemini_api_key = None
    fx.app.state.warmup.status = "ready"
    assert fx.client().get("/ready").json()["checks"]["llm_key"] is False
