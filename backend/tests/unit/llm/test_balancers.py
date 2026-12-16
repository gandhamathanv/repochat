from app.core.config import ModelSpec
from app.llm.balancers.least_used import least_used
from app.llm.balancers.priority import priority
from app.llm.balancers.round_robin import RoundRobin
from app.llm.interfaces import ModelStatus


def status(model: str, *, rpm: int | None = None, used: int = 0) -> ModelStatus:
    return ModelStatus(
        spec=ModelSpec(model=model, rpm=rpm),
        available=True,
        cooling_until=None,
        requests_this_minute=used,
        tokens_this_minute=0,
        requests_today=0,
    )


def test_priority_picks_first_available() -> None:
    assert priority([status("a"), status("b")]) == status("a")


def test_priority_returns_none_when_nothing_available() -> None:
    assert priority([]) is None


def test_round_robin_rotates_through_available_models() -> None:
    pool = [status("a"), status("b"), status("c")]
    balancer = RoundRobin()
    picked = [balancer(pool) for _ in range(4)]
    assert [p.spec.model for p in picked if p] == ["a", "b", "c", "a"]


def test_round_robin_returns_none_when_empty() -> None:
    assert RoundRobin()([]) is None


def test_least_used_picks_most_remaining_minute_budget() -> None:
    pool = [status("a", rpm=10, used=8), status("b", rpm=10, used=2), status("c", rpm=5)]
    chosen = least_used(pool)
    assert chosen is not None and chosen.spec.model == "b"


def test_least_used_ties_keep_pool_order() -> None:
    pool = [status("a", rpm=10, used=5), status("b", rpm=10, used=5)]
    chosen = least_used(pool)
    assert chosen is not None and chosen.spec.model == "a"


def test_least_used_unlimited_model_beats_limited_one() -> None:
    chosen = least_used([status("a", rpm=10), status("b")])
    assert chosen is not None and chosen.spec.model == "b"


def test_least_used_returns_none_when_empty() -> None:
    assert least_used([]) is None
