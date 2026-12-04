"""Photos and videos on a task: instructions from the admin, proof from the worker.

Ported from ``lib/media.ts`` and the old ``/api/media`` routes. Files live
under the uploads folder as ``<taskId>/<mediaId>.<ext>`` with a JPEG thumbnail
``<taskId>/<mediaId>.thumb.jpg`` for photos (the layout the Next.js app wrote,
so earlier uploads still open). File names are always server-made ids; nothing
a client sends becomes part of a path.

Images are decoded and re-encoded (turned upright, metadata such as GPS
dropped; HEIC becomes JPEG so every browser can show it) and thumbnailed.
Videos are stored as sent. Who may see or add media follows
``crew.can_access_task``; only admins add "instruction" media.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import BinaryIO, Final, Literal, Protocol

from .clock import Clock
from .crew import TaskAccessRepository, can_access_task
from .errors import (
    AdminRequired,
    Forbidden,
    NotFound,
    TooLarge,
    UnsupportedMedia,
    ValidationFailed,
)
from .models import Principal, Scope
from .ports import AuditLog

MediaKind = Literal["photo", "video"]
MediaRole = Literal["instruction", "proof"]
MEDIA_ROLES: Final = ("instruction", "proof")

IMAGE_MIME_TO_EXT: Final = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/heic": "heic",
}
VIDEO_MIME_TO_EXT: Final = {"video/mp4": "mp4", "video/quicktime": "mov", "video/webm": "webm"}
EXT_TO_MIME: Final = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
    "heic": "image/heic",
    "mp4": "video/mp4",
    "mov": "video/quicktime",
    "webm": "video/webm",
}
MAX_IMAGE_BYTES: Final = 15 * 1024 * 1024
MAX_VIDEO_BYTES: Final = 100 * 1024 * 1024
MAX_CAPTION: Final = 500
UNSUPPORTED: Final = "Unsupported file type. Use jpeg/png/webp/heic images or mp4/mov/webm videos."


def media_url(media_id: str) -> str:
    """Where the screens fetch a file. Derived from the id rather than read from the
    row, so files uploaded under the old ``/api/media`` path open at the new one."""
    return f"/api/v1/media/{media_id}"


def thumb_url(media_id: str) -> str:
    return f"/api/v1/media/{media_id}?thumb=1"


def classify(content_type: str | None, size: int) -> tuple[MediaKind, str]:
    """(kind, extension) for an upload, or the error the uploader shows."""
    mime = (content_type or "").lower()
    if mime in IMAGE_MIME_TO_EXT:
        if size > MAX_IMAGE_BYTES:
            raise TooLarge("Image is too large (max 15MB)", key="stax.error.image_too_large_max")
        kind: MediaKind = "photo"
        ext = IMAGE_MIME_TO_EXT[mime]
    elif mime in VIDEO_MIME_TO_EXT:
        if size > MAX_VIDEO_BYTES:
            raise TooLarge("Video is too large (max 100MB)", key="stax.error.video_too_large")
        kind = "video"
        ext = VIDEO_MIME_TO_EXT[mime]
    else:
        raise UnsupportedMedia(UNSUPPORTED, key="stax.error.media_unsupported")
    if size == 0:
        raise ValidationFailed("File is empty", key="stax.error.file_empty")
    return kind, ext


@dataclass(frozen=True)
class MediaRecord:
    id: str
    task_id: str
    uploader_id: str
    kind: str
    role: str
    has_thumbnail: bool
    caption: str | None
    size_bytes: int | None
    created_at: datetime

    @property
    def url(self) -> str:
        return media_url(self.id)

    @property
    def thumbnail_url(self) -> str | None:
        return thumb_url(self.id) if self.has_thumbnail else None


@dataclass(frozen=True)
class SavedMedia:
    id: str
    url: str
    thumbnail_url: str | None
    kind: MediaKind


@dataclass(frozen=True)
class ProcessedImage:
    data: bytes
    ext: str
    thumbnail: bytes | None


@dataclass(frozen=True)
class ServedFile:
    path: str
    content_type: str


class MediaRepository(TaskAccessRepository, Protocol):
    async def insert_media(
        self,
        scope: Scope,
        *,
        media_id: str,
        task_id: str,
        uploader_id: str,
        kind: str,
        role: str,
        has_thumbnail: bool,
        caption: str | None,
        size_bytes: int,
        at: datetime,
    ) -> None: ...

    async def get_media(self, scope: Scope, media_id: str) -> MediaRecord | None: ...

    async def media_for_task(self, scope: Scope, task_id: str) -> list[MediaRecord]:
        """Oldest first."""
        ...

    async def delete_media(self, scope: Scope, media_id: str) -> None: ...


class ImageProcessor(Protocol):
    async def process(self, source: BinaryIO, ext: str) -> ProcessedImage:
        """Decode, turn upright, re-encode, and make a 480px-wide JPEG thumbnail.

        Raises ``UnsupportedMedia`` when the bytes are not a readable image and
        ``TooLarge`` for an image with too many pixels to decode safely.
        """
        ...


class MediaFiles(Protocol):
    async def write_bytes(self, task_id: str, name: str, data: bytes) -> None: ...

    async def copy_from(self, task_id: str, name: str, source: BinaryIO) -> int:
        """Stream ``source`` into the file; returns the bytes written."""
        ...

    async def find_original(self, task_id: str, media_id: str) -> tuple[str, str] | None:
        """(path, extension) of ``<media_id>.<ext>``; the extension isn't stored."""
        ...

    async def thumbnail(self, task_id: str, media_id: str) -> str | None: ...

    async def remove(self, task_id: str, media_id: str) -> None:
        """Delete the original and its thumbnail; missing files are fine."""
        ...


@dataclass
class MediaService:
    repo: MediaRepository
    files: MediaFiles
    images: ImageProcessor
    clock: Clock
    audit: AuditLog

    async def upload(
        self,
        scope: Scope,
        user: Principal,
        *,
        task_id: str | None,
        role: str | None,
        content_type: str | None,
        size: int,
        source: BinaryIO,
        caption: str | None = None,
    ) -> SavedMedia:
        if not task_id:
            raise ValidationFailed("Missing taskId", key="stax.error.media_task_id_missing")
        if role not in MEDIA_ROLES:
            raise ValidationFailed(
                'role must be "instruction" or "proof"', key="stax.error.media_role_invalid"
            )
        caption = (caption or "")[:MAX_CAPTION].strip() or None
        if not await can_access_task(self.repo, scope, user, task_id):
            raise NotFound("Task not found", key="stax.error.task_not_found")
        if role == "instruction" and not user.is_admin:
            raise AdminRequired(
                "Only an admin can add instruction media",
                key="stax.error.admin_only_instruction_media",
            )
        kind, ext = classify(content_type, size)

        media_id = str(uuid.uuid4())
        if kind == "photo":
            image = await self.images.process(source, ext)
            ext = image.ext
            await self.files.write_bytes(task_id, f"{media_id}.{ext}", image.data)
            if image.thumbnail is not None:
                await self.files.write_bytes(task_id, f"{media_id}.thumb.jpg", image.thumbnail)
            stored = len(image.data)
            has_thumb = image.thumbnail is not None
        else:
            stored = await self.files.copy_from(task_id, f"{media_id}.{ext}", source)
            has_thumb = False
        try:
            await self.repo.insert_media(
                scope,
                media_id=media_id,
                task_id=task_id,
                uploader_id=user.id,
                kind=kind,
                role=role,
                has_thumbnail=has_thumb,
                caption=caption,
                size_bytes=stored,
                at=self.clock.now(),
            )
        except Exception:
            # No orphaned files when the row can't be written.
            await self.files.remove(task_id, media_id)
            raise
        await self.audit.record(
            scope,
            "media.uploaded",
            "media",
            media_id,
            {"taskId": task_id, "role": role, "kind": kind, "sizeBytes": size},
        )
        return SavedMedia(
            id=media_id,
            url=media_url(media_id),
            thumbnail_url=thumb_url(media_id) if has_thumb else None,
            kind=kind,
        )

    async def for_task(self, scope: Scope, user: Principal, task_id: str) -> list[MediaRecord]:
        if not await can_access_task(self.repo, scope, user, task_id):
            raise NotFound("Task not found", key="stax.error.task_not_found")
        return await self.repo.media_for_task(scope, task_id)

    async def open(
        self, scope: Scope, user: Principal, media_id: str, *, thumb: bool = False
    ) -> ServedFile:
        row = await self.repo.get_media(scope, media_id)
        if row is None or not await can_access_task(self.repo, scope, user, row.task_id):
            raise NotFound("Not found", key="stax.error.not_found")
        if thumb:
            path = await self.files.thumbnail(row.task_id, row.id) if row.has_thumbnail else None
            if path is None:
                raise NotFound("No thumbnail", key="stax.error.thumbnail_not_found")
            return ServedFile(path, "image/jpeg")
        found = await self.files.find_original(row.task_id, row.id)
        if found is None:
            raise NotFound("Not found", key="stax.error.not_found")
        path, ext = found
        return ServedFile(path, EXT_TO_MIME.get(ext, "application/octet-stream"))

    async def delete(self, scope: Scope, user: Principal, media_id: str) -> None:
        row = await self.repo.get_media(scope, media_id)
        if row is None:
            raise NotFound("Media not found", key="stax.error.media_not_found")
        if row.uploader_id != user.id and not user.is_admin:
            raise Forbidden(
                "Only the uploader or an admin can delete this",
                key="stax.error.media_delete_forbidden",
            )
        await self.repo.delete_media(scope, media_id)
        await self.files.remove(row.task_id, row.id)
        await self.audit.record(scope, "media.deleted", "media", media_id)
