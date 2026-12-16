"""Daily-quota boundaries: Google resets free-tier daily quotas at midnight Pacific time.

The ``tzdata`` package is a runtime dependency so the zone resolves in slim images too."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")


def pacific_day(now: float) -> str:
    """Identifier of the quota day containing ``now`` (epoch seconds)."""
    return datetime.fromtimestamp(now, PACIFIC).date().isoformat()


def next_pacific_midnight(now: float) -> float:
    """Epoch seconds of the next quota reset after ``now``."""
    local = datetime.fromtimestamp(now, PACIFIC)
    tomorrow = datetime.combine(
        local.date() + timedelta(days=1), datetime.min.time(), tzinfo=PACIFIC
    )
    return tomorrow.timestamp()
