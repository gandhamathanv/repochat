"""Background jobs as asyncio tasks in the API process.

Tasks are kept by name (so they are not garbage-collected mid-flight and can be cancelled). A
failure that escapes the job is logged with the job name and stack — never silently lost.
``cancel`` stops one job; ``shutdown`` cancels and awaits everything still running."""

from __future__ import annotations

import asyncio
import inspect
import logging
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

from app.ingestion.interfaces import JobRunner, job_runners

if TYPE_CHECKING:
    from app.container import Container

logger = logging.getLogger(__name__)


async def _await(awaitable: Awaitable[object]) -> object:
    return await awaitable


class InProcessJobRunner:
    def __init__(self) -> None:
        self._tasks: dict[str, asyncio.Task[object]] = {}

    @property
    def active(self) -> int:
        return len(self._tasks)

    def submit(self, name: str, job: Callable[[], object]) -> None:
        if name in self._tasks:
            raise ValueError(f"job {name!r} is already running")
        result = job()
        if not inspect.isawaitable(result):
            raise TypeError(f"job {name!r} must be a coroutine function")
        task = asyncio.create_task(_await(result), name=name)
        self._tasks[name] = task
        task.add_done_callback(self._on_done)
        logger.info("job submitted", extra={"job": name})

    def _on_done(self, task: asyncio.Task[object]) -> None:
        if self._tasks.get(task.get_name()) is task:
            del self._tasks[task.get_name()]
        if task.cancelled():
            logger.info("job cancelled", extra={"job": task.get_name()})
            return
        exc = task.exception()
        if exc is not None:
            logger.error(
                "job failed",
                extra={"job": task.get_name()},
                exc_info=(type(exc), exc, exc.__traceback__),
            )

    async def cancel(self, name: str) -> bool:
        task = self._tasks.get(name)
        if task is None:
            return False
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        return True

    async def join(self) -> None:
        """Wait for all current jobs (used by tests and graceful shutdown)."""
        while self._tasks:
            await asyncio.gather(*self._tasks.values(), return_exceptions=True)

    async def shutdown(self) -> None:
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


@job_runners.register("inprocess")
def build(container: Container) -> JobRunner:
    return InProcessJobRunner()
