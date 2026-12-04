"""Task media: who may upload and see it, type and size limits, the image round trip."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from PIL import Image
from pillow_heif import register_heif_opener

from app.adapters.sql.tables import TaskMediaRow

from .conftest import client, tx
from .crew_helpers import add_media_row, make_task, make_team

pytestmark = pytest.mark.anyio
register_heif_opener()


@pytest.fixture
def uploads(app, tmp_path) -> Path:
    folder = tmp_path / "uploads"
    app.state.container.settings.uploads_dir = str(folder)
    return folder


def image_bytes(fmt: str = "JPEG", size=(1200, 600), color=(30, 120, 200), **save) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, fmt, **save)
    return buf.getvalue()


async def _people(app, household):
    owner = await household.person("Owner", "admin", email="owner@example.com")
    wren = await household.person("Wren")
    sol = await household.person("Sol")
    task = await make_task(app, owner, assigned_to_user_id=wren)
    return owner, wren, sol, task


async def _upload(c, task_id, data: bytes, mime: str, role: str = "proof", name="f.jpg"):
    return await c.post(
        "/api/v1/media",
        data={"taskId": task_id, "role": role, "caption": "  front yard "},
        files={"file": (name, data, mime)},
    )


async def test_image_round_trip(app, household, uploads):
    owner, wren, sol, task = await _people(app, household)
    worker = await household.client_for(wren)
    # Tall photo shot sideways: EXIF says "rotate 90", so it's stored upright.
    exif = Image.Exif()
    exif[0x0112] = 6
    raw = image_bytes(size=(1200, 600), exif=exif.tobytes())
    r = await _upload(worker, task, raw, "image/jpeg")
    assert r.status_code == 201, r.text
    saved = r.json()
    mid = saved["id"]
    assert saved == {
        "id": mid,
        "url": f"/api/v1/media/{mid}",
        "thumbnailUrl": f"/api/v1/media/{mid}?thumb=1",
        "kind": "photo",
    }
    # Same layout as the Next.js app wrote.
    assert (uploads / task / f"{mid}.jpg").is_file()
    assert (uploads / task / f"{mid}.thumb.jpg").is_file()

    r = await worker.get(saved["url"])
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert r.headers["cache-control"] == "private, max-age=3600"
    stored = Image.open(io.BytesIO(r.content))
    assert stored.size == (600, 1200), "turned upright"
    assert not stored.getexif().get(0x0112), "metadata stripped"

    r = await worker.get(saved["thumbnailUrl"])
    assert r.headers["content-type"] == "image/jpeg"
    assert Image.open(io.BytesIO(r.content)).size == (480, 960)

    listed = (await worker.get("/api/v1/media", params={"taskId": task})).json()
    assert [(m["id"], m["role"], m["caption"], m["uploaderId"]) for m in listed] == [
        (mid, "proof", "front yard", wren)
    ]
    assert listed[0]["sizeBytes"] == (uploads / task / f"{mid}.jpg").stat().st_size

    # The admin sees it; an outsider and a stranger without a session don't.
    admin = await household.client_for(owner)
    assert (await admin.get(saved["url"])).status_code == 200
    outsider = await household.client_for(sol)
    assert (await outsider.get(saved["url"])).status_code == 404
    assert (await outsider.get("/api/v1/media", params={"taskId": task})).status_code == 404
    async with client(app) as anon:
        assert (await anon.get(saved["url"])).status_code == 401
    for c in (worker, admin, outsider):
        await c.aclose()


async def test_small_png_and_heic(app, household, uploads):
    _, wren, _, task = await _people(app, household)
    c = await household.client_for(wren)
    png = await _upload(c, task, image_bytes("PNG", size=(200, 100)), "image/png", name="a.png")
    pid = png.json()["id"]
    assert (uploads / task / f"{pid}.png").is_file()
    r = await c.get(f"/api/v1/media/{pid}?thumb=1")
    assert Image.open(io.BytesIO(r.content)).size == (200, 100), "never enlarged"
    assert (await c.get(f"/api/v1/media/{pid}")).headers["content-type"] == "image/png"

    heic = await _upload(
        c, task, image_bytes("HEIF", size=(640, 320)), "image/heic", name="IMG_1.HEIC"
    )
    assert heic.status_code == 201, heic.text
    hid = heic.json()["id"]
    assert (uploads / task / f"{hid}.jpg").is_file(), "HEIC is stored as JPEG"
    r = await c.get(f"/api/v1/media/{hid}")
    assert r.headers["content-type"] == "image/jpeg"
    assert Image.open(io.BytesIO(r.content)).size == (640, 320)
    await c.aclose()


async def test_video_is_stored_as_sent(app, household, uploads):
    _, wren, _, task = await _people(app, household)
    c = await household.client_for(wren)
    body = b"\x00\x00\x00\x18ftypmp42" + b"\x01" * 5000
    r = await _upload(c, task, body, "video/mp4", name="clip.mp4")
    assert r.status_code == 201
    saved = r.json()
    assert saved["kind"] == "video" and saved["thumbnailUrl"] is None
    got = await c.get(saved["url"])
    assert got.headers["content-type"] == "video/mp4" and got.content == body
    assert (await c.get(saved["url"] + "?thumb=1")).status_code == 404
    await c.aclose()


async def test_type_size_and_role_rules(app, household, uploads):
    owner, wren, sol, task = await _people(app, household)
    worker = await household.client_for(wren)

    async def err(data, mime, **kw):
        r = await _upload(worker, task, data, mime, **kw)
        return r.status_code, r.json()["message"]

    assert await err(b"hello", "text/plain") == (
        415,
        "Unsupported file type. Use jpeg/png/webp/heic images or mp4/mov/webm videos.",
    )
    assert await err(b"not really a png", "image/png") == (415, "That file isn't a readable image")
    assert await err(b"", "image/jpeg") == (422, "File is empty")
    assert await err(b"\0" * (15 * 1024 * 1024 + 1), "image/jpeg") == (
        413,
        "Image is too large (max 15MB)",
    )
    assert await err(image_bytes(), "image/jpeg", role="instruction") == (
        403,
        "Only an admin can add instruction media",
    )
    assert await err(image_bytes(), "image/jpeg", role="other") == (
        422,
        'role must be "instruction" or "proof"',
    )
    r = await worker.post("/api/v1/media", data={"taskId": task, "role": "proof"})
    assert r.status_code == 422 and r.json()["message"] == "Missing file"

    outsider = await household.client_for(sol)
    r = await _upload(outsider, task, image_bytes(), "image/jpeg")
    assert r.status_code == 404 and r.json()["message"] == "Task not found"
    admin = await household.client_for(owner)
    r = await _upload(admin, task, image_bytes(), "image/jpeg", role="instruction")
    assert r.status_code == 201

    # Nothing was left on disk by the rejected uploads.
    files = sorted(p.name for p in (uploads / task).iterdir())
    assert len(files) == 2 and any(f.endswith(".thumb.jpg") for f in files)
    for c in (worker, outsider, admin):
        await c.aclose()


async def test_team_list_members_can_see_media(app, household, uploads):
    owner = await household.person("Owner", "admin")
    mate = await household.person("Mate")
    team = await make_team(app, "Crew", [mate])
    from app.adapters.sql.common import ensure_team_list

    from .crew_helpers import scope_for

    async with tx(app) as s:
        team_list = await ensure_team_list(s, scope_for(owner), team, "Crew")
    task = await make_task(app, owner, list_id=team_list)
    admin = await household.client_for(owner)
    mid = (await _upload(admin, task, image_bytes(), "image/jpeg", role="instruction")).json()["id"]
    c = await household.client_for(mate)
    assert (await c.get(f"/api/v1/media/{mid}")).status_code == 200
    await admin.aclose()
    await c.aclose()


async def test_media_from_the_old_routes_still_opens(app, household, uploads):
    """Rows written by the Next.js app point at /api/media/<id>; the files are where
    it left them. Both keep working through the new routes."""
    owner, wren, _, task = await _people(app, household)
    mid = await add_media_row(
        app, task, wren, url="/api/media/legacy", thumbnail_url="/api/media/legacy?thumb=1"
    )
    folder = uploads / task
    folder.mkdir(parents=True)
    (folder / f"{mid}.webp").write_bytes(image_bytes("WEBP", size=(10, 10)))
    (folder / f"{mid}.thumb.jpg").write_bytes(image_bytes(size=(10, 10)))
    c = await household.client_for(wren)
    listed = (await c.get("/api/v1/media", params={"taskId": task})).json()
    assert listed[0]["url"] == f"/api/v1/media/{mid}"
    assert listed[0]["thumbnailUrl"] == f"/api/v1/media/{mid}?thumb=1"
    r = await c.get(listed[0]["url"])
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
    assert (await c.get(listed[0]["thumbnailUrl"])).status_code == 200
    await c.aclose()


async def test_delete_is_the_uploaders_or_an_admins(app, household, uploads):
    owner, wren, sol, task = await _people(app, household)
    worker = await household.client_for(wren)
    mid = (await _upload(worker, task, image_bytes(), "image/jpeg")).json()["id"]
    other_id = (await _upload(worker, task, image_bytes(), "image/jpeg")).json()["id"]
    outsider = await household.client_for(sol)
    r = await outsider.delete(f"/api/v1/media/{mid}")
    assert r.status_code == 403
    assert r.json()["message"] == "Only the uploader or an admin can delete this"
    assert (await worker.delete(f"/api/v1/media/{mid}")).status_code == 200
    assert not list((uploads / task).glob(f"{mid}*"))
    r = await worker.delete(f"/api/v1/media/{mid}")
    assert r.status_code == 404 and r.json()["message"] == "Media not found"
    admin = await household.client_for(owner)
    assert (await admin.delete(f"/api/v1/media/{other_id}")).status_code == 200
    async with tx(app) as s:
        assert await s.get(TaskMediaRow, other_id) is None
    for c in (worker, outsider, admin):
        await c.aclose()


async def test_proof_upload_unlocks_completion(app, household, uploads):
    owner, wren, _, _ = await _people(app, household)
    master = await make_task(app, owner, "Paint fence", photo_required=True, value_cents=500)
    admin = await household.client_for(owner)
    copy = (
        await admin.post("/api/v1/assignments", json={"taskId": master, "userId": wren})
    ).json()["assignedTaskId"]
    worker = await household.client_for(wren)
    assert (await worker.post(f"/api/v1/jobs/{copy}/complete")).status_code == 409
    assert (await _upload(worker, copy, image_bytes(), "image/jpeg")).status_code == 201
    assert (await worker.post(f"/api/v1/jobs/{copy}/complete")).status_code == 200
    await admin.aclose()
    await worker.aclose()
