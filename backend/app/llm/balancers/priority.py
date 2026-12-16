from collections.abc import Sequence

from app.llm.interfaces import Balancer, ModelStatus, balancers


def priority(statuses: Sequence[ModelStatus]) -> ModelStatus | None:
    """First available model in pool order; later models are spill-over."""
    return statuses[0] if statuses else None


@balancers.register("priority")
def build_priority(_container: object) -> Balancer:
    return priority
