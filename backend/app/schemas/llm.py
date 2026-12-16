from datetime import datetime

from pydantic import BaseModel


class ModelState(BaseModel):
    provider: str
    model: str
    available: bool
    cooling_until: datetime | None
    requests_this_minute: int
    tokens_this_minute: int
    requests_today: int
    rpm: int | None
    tpm: int | None
    rpd: int | None


class LLMStatus(BaseModel):
    pools: dict[str, list[ModelState]]
