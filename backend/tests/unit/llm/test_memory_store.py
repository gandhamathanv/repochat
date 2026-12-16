from datetime import datetime
from zoneinfo import ZoneInfo

from app.core.config import ModelSpec
from app.llm.quota_time import next_pacific_midnight
from app.llm.state_stores.memory import MemoryModelStateStore

T0 = 1_700_000_000.0


async def one(store: MemoryModelStateStore, spec: ModelSpec, now: float):  # type: ignore[no-untyped-def]
    return (await store.snapshot([spec], now))[0]


async def test_fresh_model_is_available() -> None:
    status = await one(MemoryModelStateStore(), ModelSpec(model="m", rpm=2), T0)
    assert status.available and status.requests_this_minute == 0


async def test_rpm_exhausted_then_window_slides() -> None:
    store, spec = MemoryModelStateStore(), ModelSpec(model="m", rpm=2)
    await store.record_request("m", T0)
    await store.record_request("m", T0 + 10)
    assert not (await one(store, spec, T0 + 20)).available
    after_first = await one(store, spec, T0 + 61)
    assert after_first.available and after_first.requests_this_minute == 1


async def test_tpm_budget_blocks_until_window_passes() -> None:
    store, spec = MemoryModelStateStore(), ModelSpec(model="m", tpm=100)
    await store.record_tokens("m", 100, T0)
    assert not (await one(store, spec, T0 + 1)).available
    assert (await one(store, spec, T0 + 61)).available


async def test_cooldown_blocks_until_expiry() -> None:
    store, spec = MemoryModelStateStore(), ModelSpec(model="m")
    await store.cool_down("m", T0 + 60)
    cooling = await one(store, spec, T0 + 30)
    assert not cooling.available and cooling.cooling_until == T0 + 60
    recovered = await one(store, spec, T0 + 60)
    assert recovered.available and recovered.cooling_until is None


async def test_daily_requests_reset_at_pacific_midnight() -> None:
    store, spec = MemoryModelStateStore(), ModelSpec(model="m", rpd=1)
    await store.record_request("m", T0)
    assert not (await one(store, spec, T0 + 120)).available
    assert (await one(store, spec, next_pacific_midnight(T0) + 1)).available


async def test_models_are_tracked_independently() -> None:
    store = MemoryModelStateStore()
    await store.cool_down("a", T0 + 60)
    statuses = await store.snapshot([ModelSpec(model="a"), ModelSpec(model="b")], T0)
    assert [s.available for s in statuses] == [False, True]


def test_next_pacific_midnight_is_local_midnight() -> None:
    reset = datetime.fromtimestamp(next_pacific_midnight(T0), ZoneInfo("America/Los_Angeles"))
    assert (reset.hour, reset.minute) == (0, 0)
    assert 0 < next_pacific_midnight(T0) - T0 <= 24 * 3600
