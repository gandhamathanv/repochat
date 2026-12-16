"""Root fixtures shared by every test package. Keep this file small: each area adds its own
directory-level conftest.py (tests/unit/<area>/conftest.py) instead of editing this one."""

import os

import pytest

from app.core.config import Settings


@pytest.fixture
def settings() -> Settings:
    """Settings isolated from the developer's .env and environment-specific values."""
    return Settings(_env_file=None, gemini_api_key="test-key")  # type: ignore[call-arg, arg-type]


@pytest.fixture
def database_url() -> str:
    """Postgres for `db`-marked integration tests (docker compose `db` service)."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set (start `docker compose up db`)")
    return url
