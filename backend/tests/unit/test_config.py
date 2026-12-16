import pytest

from app.core.config import ModelSpec, Settings


def make() -> Settings:
    return Settings(_env_file=None)  # type: ignore[call-arg]


def test_settings_defaults_need_no_environment() -> None:
    settings = make()
    assert settings.gemini_api_key is None
    assert settings.llm_balancer == "priority"
    assert settings.llm_models[0].provider == "gemini"


def test_settings_load_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "g-secret")
    monkeypatch.setenv("LLM_BALANCER", "round_robin")
    monkeypatch.setenv("LLM_TRANSIENT_RETRIES", "2")
    monkeypatch.setenv("CORS_ORIGINS", '["http://a.test"]')
    settings = make()
    assert settings.llm_balancer == "round_robin"
    assert settings.llm_transient_retries == 2
    assert settings.cors_origins == ["http://a.test"]
    assert settings.gemini_api_key is not None
    assert settings.gemini_api_key.get_secret_value() == "g-secret"


def test_settings_secret_is_masked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "g-secret")
    assert "g-secret" not in repr(make())


def test_settings_model_pool_parses_from_json(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_MODELS", '[{"provider":"gemini","model":"m1","rpm":5}]')
    assert make().llm_models == [ModelSpec(model="m1", rpm=5)]


def test_settings_new_knob_defaults() -> None:
    settings = make()
    assert settings.repo_facts_source == "postgres"
    assert settings.db_connect_timeout_seconds == 30
    assert settings.llm_backoff_base_seconds == 0.5
    assert settings.max_snippet_chars == 4000


def test_settings_new_knobs_load_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_BACKOFF_BASE_SECONDS", "2")
    monkeypatch.setenv("MAX_SNIPPET_CHARS", "100")
    settings = make()
    assert settings.llm_backoff_base_seconds == 2
    assert settings.max_snippet_chars == 100
