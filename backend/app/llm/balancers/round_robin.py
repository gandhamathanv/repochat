from collections.abc import Sequence

from app.llm.interfaces import Balancer, ModelStatus, balancers


class RoundRobin:
    """Rotate across the currently available models."""

    def __init__(self) -> None:
        self._next = 0

    def __call__(self, statuses: Sequence[ModelStatus]) -> ModelStatus | None:
        if not statuses:
            return None
        chosen = statuses[self._next % len(statuses)]
        self._next += 1
        return chosen


@balancers.register("round_robin")
def build_round_robin(_container: object) -> Balancer:
    return RoundRobin()
