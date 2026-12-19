"""File uploads with size and type limits, and downloads that resume (py-cheema-api 1.0.x).

- ``UploadFile = File()`` and ``Form()``: a multipart upload with a note beside the file. Parts are
  spooled to disk past ``multipart_spool_threshold``; ``multipart_max_file_size`` (from ``[uploads]
  max_file_kb``) answers 413 before a large file is read to the end.
- ``check_upload()`` (1.2.1) reads the file's real type from its bytes, so a script sent as
  ``photo.png`` with ``Content-Type: image/png`` is refused, and checks ZIP-based files for zip bombs.
  ``safe_filename()`` cleans the name kept for the download.
- ``FileResponse``: the download sends ``ETag``, ``Accept-Ranges`` and answers ``Range`` requests
  with 206, so a browser or ``curl -C -`` can resume a broken download.

Uploads and downloads are staff only, like cancelling an order. Files keep a random id as their
name on disk, so a client's file name never becomes a path.
"""

from __future__ import annotations

import asyncio
import json
import mimetypes
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path as FilePath
from typing import Annotated

from cheema import (
    APIRouter,
    File,
    FileResponse,
    Form,
    HTTPError,
    Path,
    Request,
    Response,
    UploadFile,
    status,
)
from cheema.uploads import check_upload, safe_filename

from cheema_api_sample.core.app_config import upload_settings
from cheema_api_sample.core.problems import FILE_NOT_FOUND, FILE_TYPE_NOT_ALLOWED
from cheema_api_sample.core.security import StaffUser
from cheema_api_sample.schemas.file import StoredFile

router = APIRouter(prefix="/files", tags=["files"])

UPLOAD_DIR = FilePath(upload_settings.folder)
FileId = Annotated[str, Path(pattern="^[0-9a-f]{32}$", description="File id from the upload")]
EXTENSIONS = {"text/plain": ".txt", "text/csv": ".csv", "image/jpeg": ".jpg"}
# The type the bytes show for each type a client may send. A CSV file's bytes are plain text.
BYTE_TYPES = {"text/csv": "text/plain"}


def _extension(content_type: str) -> str:
    # FileResponse picks the download's Content-Type from this extension.
    return EXTENSIONS.get(content_type) or mimetypes.guess_extension(content_type) or ".bin"


def _metadata_path(file_id: str) -> FilePath:
    return UPLOAD_DIR / f"{file_id}.json"


def _save(upload: UploadFile, target: FilePath, metadata: dict) -> None:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    upload.file.seek(0)
    with target.open("wb") as out:
        shutil.copyfileobj(upload.file, out)
    _metadata_path(metadata["id"]).write_text(json.dumps(metadata), encoding="utf-8")


def _not_found(file_id: str) -> HTTPError:
    return HTTPError(status.HTTP_404_NOT_FOUND, "File not found", {"file_id": file_id}, problem_type=FILE_NOT_FOUND)


@router.post(
    "/",
    response_model=StoredFile,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a file (staff only)",
    responses={
        401: {"description": "No token"},
        403: {"description": "Not staff"},
        413: {"description": "File larger than [uploads] max_file_kb"},
        415: {"description": "Type not in [uploads] allowed_types"},
    },
)
async def upload_file(
    req: Request,
    response: Response,
    file: Annotated[UploadFile, File(description="The file to store")],
    note: Annotated[str | None, Form(max_length=200, description="Optional note kept with the file")] = None,
    me=StaffUser,
):
    # The type the client sent first, then the type its bytes show.
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if content_type not in upload_settings.allowed_types:
        raise HTTPError(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            "This file type isn't allowed",
            {"content_type": content_type, "allowed": list(upload_settings.allowed_types)},
            problem_type=FILE_TYPE_NOT_ALLOWED,
        )
    if not file.size:
        raise HTTPError(status.HTTP_400_BAD_REQUEST, "The file is empty")
    # 415 when the bytes don't match the type sent: an HTML page sent as text/plain is caught here.
    await check_upload(file, allowed=[BYTE_TYPES.get(content_type, content_type)])
    file_id = uuid.uuid4().hex
    metadata = {
        "id": file_id,
        # The client's name without folders or odd characters, for the download's Content-Disposition.
        "filename": safe_filename(file.filename, default="upload"),
        "content_type": content_type,
        "size": file.size,
        "note": note,
        "uploaded_by": me.get("sub", "unknown"),
        "uploaded_at": datetime.now(UTC).isoformat(),
        "stored_as": f"{file_id}{_extension(content_type)}",
    }
    await asyncio.to_thread(_save, file, UPLOAD_DIR / metadata["stored_as"], metadata)
    download_url = req.url_path_for("v2:download_file", file_id=file_id)
    response.headers["location"] = download_url
    return {**metadata, "download_url": download_url}


@router.get(
    "/{file_id}",
    summary="Download a file (staff only); supports Range",
    responses={200: {"description": "The file"}, 206: {"description": "Part of the file"}, 404: {}},
)
async def download_file(file_id: FileId, me=StaffUser):
    try:
        metadata = json.loads(_metadata_path(file_id).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise _not_found(file_id) from None
    path = UPLOAD_DIR / metadata["stored_as"]
    if not path.is_file():
        raise _not_found(file_id)
    return FileResponse(str(path), filename=metadata["filename"], headers=[(b"x-content-type-options", b"nosniff")])
