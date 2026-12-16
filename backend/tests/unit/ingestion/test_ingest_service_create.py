from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.ingestion.services.pipeline import PipelineIngestService
from tests.unit.api.conftest import FakeRepoRegistry


class FakeJobRunner:
    def __init__(self) -> None:
        self.submitted: list[str] = []

    def submit(self, name: str, job: Any) -> None:
        self.submitted.append(name)


def service(registry: Any) -> tuple[PipelineIngestService, FakeJobRunner]:
    runner = FakeJobRunner()
    container = SimpleNamespace(
        repo_registry=registry,
        job_runner=runner,
        settings=SimpleNamespace(max_concurrent_ingests=1),
    )
    return PipelineIngestService(container), runner  # type: ignore[arg-type]


async def test_create_from_url_derives_name_registers_and_schedules() -> None:
    registry = FakeRepoRegistry()
    svc, runner = service(registry)
    repo = await svc.create_from_url("https://github.com/pallets/flask")
    assert (repo.name, repo.source, repo.url) == (
        "pallets/flask",
        "github",
        "https://github.com/pallets/flask",
    )
    assert len(runner.submitted) == 1 and str(repo.id) in runner.submitted[0]


async def test_create_from_upload_moves_file_next_to_itself_and_schedules(tmp_path: Path) -> None:
    saved = tmp_path / "abc.part"
    saved.write_bytes(b"PK\x03\x04")
    svc, runner = service(FakeRepoRegistry())
    repo = await svc.create_from_upload(saved, "proj")
    assert repo.name == "proj" and repo.source == "zip"
    assert not saved.exists()
    assert (tmp_path / f"{repo.id}.zip").read_bytes() == b"PK\x03\x04"
    assert len(runner.submitted) == 1


async def test_create_from_upload_removes_saved_file_when_registration_fails(
    tmp_path: Path,
) -> None:
    class BrokenRegistry(FakeRepoRegistry):
        async def create(self, **_: Any) -> Any:
            raise RuntimeError("db down")

    saved = tmp_path / "abc.part"
    saved.write_bytes(b"PK\x03\x04")
    svc, runner = service(BrokenRegistry())
    with pytest.raises(RuntimeError):
        await svc.create_from_upload(saved, "proj")
    assert not saved.exists() and runner.submitted == []
