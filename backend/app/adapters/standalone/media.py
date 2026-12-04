"""Media on local disk, and image handling with Pillow (+ pillow-heif for HEIC).

The layout is the one the Next.js app wrote: ``<uploads>/<taskId>/<mediaId>.<ext>``
and ``<mediaId>.thumb.jpg`` beside it. Blocking file and image work runs in a
worker thread so a 100 MB video or a big photo doesn't stall other requests.
"""

from __future__ import annotations

import io
import re
import shutil
import warnings
from pathlib import Path
from typing import BinaryIO

import anyio.to_thread
from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

from ...domain.errors import TooLarge, UnsupportedMedia
from ...domain.media import ProcessedImage

register_heif_opener()

THUMB_WIDTH = 480
THUMB_QUALITY = 70
PHOTO_QUALITY = 90
# Ids are server-made UUIDs; anything else must never reach a path.
_SAFE = re.compile(r"^[A-Za-z0-9-]{1,64}$")
_SAFE_NAME = re.compile(r"^[A-Za-z0-9-]{1,64}(\.thumb)?\.[a-z0-9]{2,5}$")

# What each upload extension is stored as. HEIC becomes JPEG: most browsers
# can't show HEIC, and re-encoding is happening anyway.
_STORE_AS = {
    "jpg": ("jpg", "JPEG"),
    "heic": ("jpg", "JPEG"),
    "png": ("png", "PNG"),
    "webp": ("webp", "WEBP"),
}


def _flatten(img: Image.Image) -> Image.Image:
    """RGB for JPEG: transparency goes onto white."""
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.getchannel("A"))
        return bg
    return img.convert("RGB") if img.mode != "RGB" else img


def process_image(data: bytes, ext: str) -> ProcessedImage:
    """Decode, turn upright per EXIF, re-encode without metadata, and thumbnail."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img = Image.open(io.BytesIO(data))
            img.load()
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise TooLarge("Image is too large", key="stax.error.image_too_large") from exc
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as exc:
        raise UnsupportedMedia(
            "That file isn't a readable image", key="stax.error.image_unreadable"
        ) from exc

    img = ImageOps.exif_transpose(img) or img
    out_ext, fmt = _STORE_AS.get(ext, ("jpg", "JPEG"))
    buf = io.BytesIO()
    if fmt == "JPEG":
        _flatten(img).save(buf, "JPEG", quality=PHOTO_QUALITY, optimize=True)
    elif fmt == "PNG":
        img.save(buf, "PNG", optimize=True)
    else:
        img.save(buf, "WEBP", quality=PHOTO_QUALITY)

    thumb = _flatten(img)
    if thumb.width > THUMB_WIDTH:
        height = max(1, round(thumb.height * THUMB_WIDTH / thumb.width))
        thumb = thumb.resize((THUMB_WIDTH, height), Image.Resampling.LANCZOS)
    tbuf = io.BytesIO()
    thumb.save(tbuf, "JPEG", quality=THUMB_QUALITY)
    return ProcessedImage(data=buf.getvalue(), ext=out_ext, thumbnail=tbuf.getvalue())


class PillowImageProcessor:
    async def process(self, source: BinaryIO, ext: str) -> ProcessedImage:
        def run() -> ProcessedImage:
            source.seek(0)
            return process_image(source.read(), ext)

        return await anyio.to_thread.run_sync(run)


class LocalMediaFiles:
    def __init__(self, base_dir: str | Path) -> None:
        self.base = Path(base_dir).resolve()

    def _dir(self, task_id: str) -> Path:
        if not _SAFE.match(task_id):
            raise ValueError("bad task id")
        return self.base / task_id

    def _path(self, task_id: str, name: str) -> Path:
        if not _SAFE_NAME.match(name):
            raise ValueError("bad file name")
        return self._dir(task_id) / name

    async def write_bytes(self, task_id: str, name: str, data: bytes) -> None:
        path = self._path(task_id, name)

        def run() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

        await anyio.to_thread.run_sync(run)

    async def copy_from(self, task_id: str, name: str, source: BinaryIO) -> int:
        path = self._path(task_id, name)

        def run() -> int:
            path.parent.mkdir(parents=True, exist_ok=True)
            source.seek(0)
            with path.open("wb") as out:
                shutil.copyfileobj(source, out, 1024 * 1024)
            return path.stat().st_size

        return await anyio.to_thread.run_sync(run)

    async def find_original(self, task_id: str, media_id: str) -> tuple[str, str] | None:
        if not _SAFE.match(media_id):
            return None
        folder = self._dir(task_id)
        prefix = f"{media_id}."

        def run() -> tuple[str, str] | None:
            if not folder.is_dir():
                return None
            for entry in folder.iterdir():
                name = entry.name
                if name.startswith(prefix) and not name.endswith(".thumb.jpg") and entry.is_file():
                    return str(entry), name[len(prefix) :].lower()
            return None

        return await anyio.to_thread.run_sync(run)

    async def thumbnail(self, task_id: str, media_id: str) -> str | None:
        if not _SAFE.match(media_id):
            return None
        path = self._dir(task_id) / f"{media_id}.thumb.jpg"
        return str(path) if await anyio.to_thread.run_sync(path.is_file) else None

    async def remove(self, task_id: str, media_id: str) -> None:
        found = await self.find_original(task_id, media_id)
        thumb = self._dir(task_id) / f"{media_id}.thumb.jpg"

        def run() -> None:
            if found:
                Path(found[0]).unlink(missing_ok=True)
            thumb.unlink(missing_ok=True)

        await anyio.to_thread.run_sync(run)
