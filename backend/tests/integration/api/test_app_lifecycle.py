import importlib
import sys

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_module_import_needs_no_env_or_database(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    sys.modules.pop("app.main", None)
    module = importlib.import_module("app.main")
    assert module.app.title


@pytest.mark.db
def test_lifespan_opens_database_applies_migrations_and_reports_ready_checks(
    database_url: str,
) -> None:
    settings = Settings(_env_file=None, database_url=database_url, embedder="missing")  # type: ignore[call-arg]
    with TestClient(create_app(settings)) as client:
        checks = client.get("/ready").json()["checks"]
    assert checks["database"] and checks["migrations"] and checks["vector_dim"]
