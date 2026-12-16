"""Request-scoped usage recording.

Parts with a fixed interface (e.g. ``QueryRewriter.rewrite -> str``) cannot return usage, so the
pipeline exposes the current request's ``UsageTracker`` through a contextvar while it calls them.
Set it with ``use_tracker`` around the call only (never across an async generator boundary)."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from app.schemas.chat import UsageStep
from app.usage.interfaces import UsageTracker

_current_tracker: ContextVar[UsageTracker | None] = ContextVar("usage_tracker", default=None)


@contextmanager
def use_tracker(tracker: UsageTracker) -> Iterator[None]:
    token = _current_tracker.set(tracker)
    try:
        yield
    finally:
        _current_tracker.reset(token)


def record_usage(step: UsageStep) -> bool:
    """Record ``step`` on the current request's tracker. Returns False when none is active."""
    tracker = _current_tracker.get()
    if tracker is None:
        return False
    tracker.record(step)
    return True
