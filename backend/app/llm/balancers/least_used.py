from collections.abc import Sequence

from app.llm.interfaces import Balancer, ModelStatus, balancers


def least_used(statuses: Sequence[ModelStatus]) -> ModelStatus | None:
    """Most remaining per-minute request budget; ties keep pool order."""
    best: ModelStatus | None = None
    for status in statuses:
        if best is None or status.remaining_minute_requests > best.remaining_minute_requests:
            best = status
    return best


@balancers.register("least_used")
def build_least_used(_container: object) -> Balancer:
    return least_used
