"""Task photos and videos: upload, list, serve, delete (was Next's /api/media)."""

from __future__ import annotations

import os
from typing import Annotated

from fastapi import APIRouter, File, Form, Query, UploadFile, status
from fastapi.responses import FileResponse

from ...domain.errors import ValidationFailed
from ..deps import CurrentUser, TenantScope
from ..schemas import ApiModel, Ok, Timestamp
from .crew_deps import Media

router = APIRouter(prefix="/media", tags=["crew"])


class SavedMediaOut(ApiModel):
    id: str
    url: str
    thumbnail_url: str | None
    kind: str


class MediaOut(ApiModel):
    id: str
    task_id: str
    uploader_id: str
    kind: str
    role: str
    url: str
    thumbnail_url: str | None
    caption: str | None
    size_bytes: int | None
    created_at: Timestamp


def _size(upload: UploadFile) -> int:
    if upload.size is not None:
        return upload.size
    f = upload.file
    here = f.tell()
    f.seek(0, os.SEEK_END)
    size = f.tell()
    f.seek(here)
    return size


@router.post("", response_model=SavedMediaOut, status_code=status.HTTP_201_CREATED)
async def upload(
    user: CurrentUser,
    scope: TenantScope,
    media: Media,
    file: Annotated[UploadFile | None, File()] = None,
    task_id: Annotated[str | None, Form(alias="taskId")] = None,
    role: Annotated[str | None, Form()] = None,
    caption: Annotated[str | None, Form()] = None,
):
    """Multipart: ``file``, ``taskId``, ``role`` (instruction|proof), ``caption``.

    Images up to 15 MB (jpeg/png/webp/heic), videos up to 100 MB (mp4/mov/webm).
    Only admins add instruction media.
    """
    if file is None:
        raise ValidationFailed("Missing file", key="stax.error.file_missing")
    try:
        saved = await media.upload(
            scope,
            user,
            task_id=task_id,
            role=role,
            content_type=file.content_type,
            size=_size(file),
            source=file.file,
            caption=caption,
        )
    finally:
        await file.close()
    return SavedMediaOut.model_validate(saved)


@router.get("", response_model=list[MediaOut])
async def task_media(
    user: CurrentUser,
    scope: TenantScope,
    media: Media,
    task_id: str = Query(alias="taskId"),
):
    """A task's media, oldest first. 404 for a task the caller can't see."""
    return [MediaOut.model_validate(m) for m in await media.for_task(scope, user, task_id)]


@router.get("/{media_id}")
async def serve(
    media_id: str,
    user: CurrentUser,
    scope: TenantScope,
    media: Media,
    thumb: str | None = None,
) -> FileResponse:
    """The original file, or its JPEG thumbnail with ``?thumb=1``."""
    found = await media.open(scope, user, media_id, thumb=thumb == "1")
    return FileResponse(
        found.path,
        media_type=found.content_type,
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.delete("/{media_id}", response_model=Ok)
async def delete(media_id: str, user: CurrentUser, scope: TenantScope, media: Media):
    """The uploader or an admin."""
    await media.delete(scope, user, media_id)
    return Ok()
