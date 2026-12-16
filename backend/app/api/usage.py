import time
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.api.deps import ContainerDep
from app.core.config import ModelSpec
from app.llm.interfaces import ModelStatus
from app.schemas.llm import LLMStatus, ModelState
from app.usage.interfaces import UsageReport

router = APIRouter(prefix="/api", tags=["usage"])


def to_model_state(status: ModelStatus) -> ModelState:
    cooling = (
        datetime.fromtimestamp(status.cooling_until).astimezone() if status.cooling_until else None
    )
    return ModelState(
        provider=status.spec.provider,
        model=status.spec.model,
        available=status.available,
        cooling_until=cooling,
        requests_this_minute=status.requests_this_minute,
        tokens_this_minute=status.tokens_this_minute,
        requests_today=status.requests_today,
        rpm=status.spec.rpm,
        tpm=status.spec.tpm,
        rpd=status.spec.rpd,
    )


@router.get("/usage")
async def usage(
    container: ContainerDep,
    repo_id: Annotated[UUID | None, Query()] = None,
    since: Annotated[datetime | None, Query()] = None,
) -> UsageReport:
    return await container.usage_store.report(repo_id, since)


@router.get("/llm/status")
async def llm_status(container: ContainerDep) -> LLMStatus:
    settings = container.settings
    store = container.model_state_store
    now = time.time()
    pools: dict[str, list[ModelSpec]] = {
        "answer": settings.llm_models,
        "rewrite": settings.rewrite_models,
    }
    return LLMStatus(
        pools={
            name: [to_model_state(s) for s in await store.snapshot(specs, now)]
            for name, specs in pools.items()
        }
    )
