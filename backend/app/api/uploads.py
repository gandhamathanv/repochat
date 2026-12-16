"""Upload handling: a request guard (CSRF header + body-size cap enforced while the body
arrives) and streaming the uploaded zip to disk with a size cap."""

import asyncio
import uuid
from pathlib import Path
from typing import BinaryIO

from fastapi import UploadFile
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.errors import ForbiddenError, UploadTooLargeError, error_response
from app.core.errors import AppError, InvalidInputError

UPLOAD_PATH = "/api/repos/upload"
# A custom header cannot be sent cross-origin without a CORS preflight, so requiring it keeps
# other sites from submitting forms/uploads to this API with the user's browser.
CSRF_HEADER = "X-Requested-With"
CSRF_VALUE = "codedocs"
MULTIPART_OVERHEAD_BYTES = 1024 * 1024

CHUNK_BYTES = 1024 * 1024
ZIP_MAGIC = (b"PK\x03\x04", b"PK\x05\x06")
MAX_NAME_CHARS = 100


def derive_repo_name(filename: str | None, name: str | None) -> str:
    """Display name: explicit ``name`` field, else the file's stem."""
    chosen = (name or "").strip() or Path(filename or "").stem.strip()
    if not chosen:
        raise InvalidInputError("A repository name or a file name is required.")
    return chosen[:MAX_NAME_CHARS]


def require_zip_filename(filename: str | None) -> None:
    if not filename or not filename.lower().endswith(".zip"):
        raise InvalidInputError("Only .zip uploads are supported.")


def _open_target(uploads_dir: Path) -> tuple[Path, BinaryIO]:
    uploads_dir.mkdir(parents=True, exist_ok=True)
    target = uploads_dir / f"{uuid.uuid4().hex}.part"
    return target, target.open("wb")


async def save_upload(file: UploadFile, uploads_dir: Path, max_bytes: int) -> Path:
    """Write the upload to a temporary file under ``uploads_dir`` and return its path.
    Raises UploadTooLargeError (413) or InvalidInputError (422); partial files are removed."""
    target, out = await asyncio.to_thread(_open_target, uploads_dir)
    written = 0
    try:
        with out:
            while chunk := await file.read(CHUNK_BYTES):
                if written == 0 and not chunk.startswith(ZIP_MAGIC):
                    raise InvalidInputError("The uploaded file is not a valid zip archive.")
                written += len(chunk)
                if written > max_bytes:
                    raise UploadTooLargeError(
                        f"The upload exceeds the {max_bytes // (1024 * 1024)} MB limit."
                    )
                await asyncio.to_thread(out.write, chunk)
        if written == 0:
            raise InvalidInputError("The uploaded file is empty.")
    except BaseException:
        await asyncio.to_thread(target.unlink, missing_ok=True)
        raise
    return target


def _too_large(max_bytes: int) -> UploadTooLargeError:
    return UploadTooLargeError(f"The upload exceeds the {max_bytes // (1024 * 1024)} MB limit.")


class UploadGuardMiddleware:
    """ASGI guard for ``POST /api/repos/upload``, run before the body is parsed:
    requires the CSRF header (403) and rejects a body bigger than ``max_bytes`` plus multipart
    overhead (413), by ``Content-Length`` up front and by counting bytes for chunked requests."""

    def __init__(self, app: ASGIApp, *, max_bytes: int) -> None:
        self._app = app
        self._limit = max_bytes + MULTIPART_OVERHEAD_BYTES
        self._max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST" or scope["path"] != UPLOAD_PATH:
            await self._app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        try:
            self._check_headers(headers)
        except AppError as exc:
            await error_response(exc.status_code, exc.code, exc.message)(scope, receive, send)
            return
        await self._app(scope, self._counting(receive), send)

    def _check_headers(self, headers: Headers) -> None:
        if not headers.get(CSRF_HEADER):
            raise ForbiddenError(f"The {CSRF_HEADER} header is required.")
        declared = headers.get("content-length", "")
        if declared.isdigit() and int(declared) > self._limit:
            raise _too_large(self._max_bytes)

    def _counting(self, receive: Receive) -> Receive:
        received = 0

        async def counted() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self._limit:
                    raise HTTPException(413, _too_large(self._max_bytes).message)
            return message

        return counted
