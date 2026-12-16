import time
from datetime import UTC, datetime
from uuid import uuid4

from app.core.config import ModelSpec
from tests.unit.api.conftest import Fixture


def test_usage_passes_filters_to_store(fx: Fixture) -> None:
    repo_id = uuid4()
    response = fx.client().get(f"/api/usage?repo_id={repo_id}&since=2026-01-01T00:00:00Z")
    assert response.status_code == 200
    assert response.json()["total_tokens"] == 15
    assert fx.usage.queries == [(repo_id, datetime(2026, 1, 1, tzinfo=UTC))]


def test_usage_filters_are_optional(fx: Fixture) -> None:
    fx.client().get("/api/usage")
    assert fx.usage.queries == [(None, None)]


async def test_llm_status_lists_both_pools_with_state(fx: Fixture) -> None:
    fx.settings.llm_models = [ModelSpec(model="a", rpm=10)]
    fx.settings.rewrite_models = [ModelSpec(model="b")]
    await fx.state_store.cool_down("a", time.time() + 600)
    response = fx.client().get("/api/llm/status")
    pools = response.json()["pools"]
    assert [m["model"] for m in pools["answer"]] == ["a"]
    assert pools["answer"][0]["available"] is False
    assert pools["answer"][0]["cooling_until"] is not None
    assert pools["answer"][0]["rpm"] == 10
    assert pools["rewrite"][0]["available"] is True
    assert pools["rewrite"][0]["cooling_until"] is None
