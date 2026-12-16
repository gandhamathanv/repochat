from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Form, Query, Response, UploadFile
from pydantic import AfterValidator

from app.api.deps import ContainerDep
from app.api.uploads import derive_repo_name, require_zip_filename, save_upload
from app.core.errors import FileNotFoundInRepoError, NotFoundError
from app.generation.context import blob_url
from app.generation.preconditions import ensure_repo_ready
from app.schemas.chat import MAX_MENTION_PATH_CHARS, normalize_repo_path
from app.schemas.repo import CreateRepoFromUrl, FileContent, Repo, RepoFilesResponse

router = APIRouter(prefix="/api/repos", tags=["repos"])


@router.post("", status_code=202)
async def create_repo(body: CreateRepoFromUrl, container: ContainerDep) -> Repo:
    return await container.ingest_service.create_from_url(body.url)


@router.post("/upload", status_code=202)
async def upload_repo(
    container: ContainerDep,
    file: Annotated[UploadFile, File()],
    name: Annotated[str | None, Form()] = None,
) -> Repo:
    require_zip_filename(file.filename)
    repo_name = derive_repo_name(file.filename, name)
    settings = container.settings
    saved = await save_upload(
        file, Path(settings.repos_dir) / "uploads", settings.max_repo_mb * 1024 * 1024
    )
    return await container.ingest_service.create_from_upload(saved, repo_name)


@router.get("")
async def list_repos(container: ContainerDep) -> list[Repo]:
    return await container.repo_registry.list()


@router.get("/{repo_id}")
async def get_repo(repo_id: UUID, container: ContainerDep) -> Repo:
    repo = await container.repo_registry.get(repo_id)
    if repo is None:
        raise NotFoundError("Repository not found.")
    return repo


@router.get("/{repo_id}/files")
async def list_repo_files(repo_id: UUID, container: ContainerDep) -> RepoFilesResponse:
    await ensure_repo_ready(container.repo_registry, repo_id)
    return RepoFilesResponse(files=await container.repo_files.list_files(repo_id))


@router.get("/{repo_id}/files/content")
async def get_file_content(
    repo_id: UUID,
    container: ContainerDep,
    path: Annotated[
        str,
        Query(min_length=1, max_length=MAX_MENTION_PATH_CHARS),
        AfterValidator(normalize_repo_path),
    ],
) -> FileContent:
    repo = await ensure_repo_ready(container.repo_registry, repo_id)
    stored = await container.repo_files.get_content(repo_id, path)
    if stored is None:
        raise FileNotFoundInRepoError()
    return stored.model_copy(update={"url": blob_url(repo, stored.path)})


@router.delete("/{repo_id}", status_code=204)
async def delete_repo(repo_id: UUID, container: ContainerDep) -> Response:
    if not await container.ingest_service.delete(repo_id):
        raise NotFoundError("Repository not found.")
    return Response(status_code=204)
