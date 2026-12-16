import asyncio
import logging

import pytest

from app.ingestion.job_runners.inprocess import InProcessJobRunner


async def test_runner_runs_job_and_forgets_it() -> None:
    runner = InProcessJobRunner()
    done: list[str] = []

    async def job() -> None:
        done.append("ok")

    runner.submit("job-1", job)
    await runner.join()
    assert done == ["ok"]
    assert runner.active == 0


async def test_runner_logs_failures_with_job_name(caplog: pytest.LogCaptureFixture) -> None:
    runner = InProcessJobRunner()

    async def job() -> None:
        raise ValueError("boom")

    with caplog.at_level(logging.ERROR):
        runner.submit("ingest:abc", job)
        await runner.join()
    record = next(r for r in caplog.records if r.getMessage() == "job failed")
    assert record.__dict__["job"] == "ingest:abc"
    assert record.exc_info is not None


async def test_runner_shutdown_cancels_running_jobs() -> None:
    runner = InProcessJobRunner()
    started = asyncio.Event()

    async def job() -> None:
        started.set()
        await asyncio.Event().wait()

    runner.submit("slow", job)
    await started.wait()
    await runner.shutdown()
    assert runner.active == 0


async def test_runner_rejects_non_coroutine_jobs() -> None:
    with pytest.raises(TypeError):
        InProcessJobRunner().submit("sync", lambda: None)


async def test_runner_cancel_stops_named_job_and_reports_unknown() -> None:
    runner = InProcessJobRunner()
    started = asyncio.Event()
    finished: list[str] = []

    async def job() -> None:
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            finished.append("cleaned")

    runner.submit("ingest:1", job)
    await started.wait()
    assert await runner.cancel("ingest:1") is True
    assert finished == ["cleaned"]
    assert runner.active == 0
    assert await runner.cancel("ingest:1") is False


async def test_runner_rejects_duplicate_running_job_name() -> None:
    runner = InProcessJobRunner()

    async def job() -> None:
        await asyncio.Event().wait()

    runner.submit("dup", job)
    await asyncio.sleep(0)
    with pytest.raises(ValueError, match="already running"):
        runner.submit("dup", job)
    await runner.shutdown()
