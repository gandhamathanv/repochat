"""Shared in-memory accumulation for usage trackers; stores subclass it to add ``flush``."""

from app.schemas.chat import UsageStep, UsageSummary, UsageTotals


class RecordingTracker:
    def __init__(self, request_id: str) -> None:
        self.request_id = request_id
        self.steps: list[UsageStep] = []

    def record(self, step: UsageStep) -> UsageSummary:
        self.steps.append(step)
        return self.summary()

    def summary(self) -> UsageSummary:
        inp = sum(s.input_tokens for s in self.steps)
        out = sum(s.output_tokens for s in self.steps)
        return UsageSummary(
            request_id=self.request_id,
            steps=list(self.steps),
            total=UsageTotals(input=inp, output=out, total=inp + out),
        )
