"""Task comments: who sees them, attachments, notifications, read markers."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.adapters.sql.tables import TaskCommentRow

from .conftest import tx
from .crew_helpers import add_media_row, clear_sent, make_task, sent

pytestmark = pytest.mark.anyio


async def _job(app, household):
    owner = await household.person("Owner", "admin", email="owner@example.com")
    wren = await household.person("Wren")
    sol = await household.person("Sol")
    master = await make_task(app, owner, "Paint fence")
    admin = await household.client_for(owner)
    copy = (
        await admin.post("/api/v1/assignments", json={"taskId": master, "userId": wren})
    ).json()["assignedTaskId"]
    clear_sent(app)
    return owner, wren, sol, master, copy, admin


async def _post(c, task_id, body, media_ids=None):
    payload = {"taskId": task_id, "body": body}
    if media_ids is not None:
        payload["mediaIds"] = media_ids
    return await c.post("/api/v1/comments", json=payload)


async def test_thread_notifications_go_to_the_other_side(app, household):
    owner, wren, _, master, copy, admin = await _job(app, household)
    worker = await household.client_for(wren)
    r = await _post(worker, copy, "  Which shade of white? ")
    assert r.status_code == 201
    assert sent(app) == [
        {
            "user_id": owner,
            "title": "💬 Paint fence",
            "body": "Which shade of white?",
            "url": f"/tasks/{master}",
        }
    ]
    clear_sent(app)
    long = (
        "Eggshell, the can is in the garage next to the bikes. Use the wide brush please, thanks!!"
    )
    assert len(long) > 80
    await _post(admin, copy, long)
    assert sent(app) == [
        {
            "user_id": wren,
            "title": "💬 Paint fence",
            "body": long[:77] + "...",
            "url": f"/jobs/{copy}",
        }
    ]
    thread = (await worker.get("/api/v1/comments", params={"taskId": copy})).json()
    assert [(c["body"], c["mine"], c["authorName"]) for c in thread] == [
        ("Which shade of white?", True, "Wren"),
        (long, False, "Owner"),
    ]
    await worker.aclose()
    await admin.aclose()


async def test_who_may_read_and_post(app, household):
    owner, wren, sol, master, copy, admin = await _job(app, household)
    outsider = await household.client_for(sol)
    r = await outsider.get("/api/v1/comments", params={"taskId": copy})
    assert r.status_code == 404
    r = await _post(outsider, copy, "hi")
    assert r.status_code == 404 and r.json()["message"] == "Task not found"
    # Marking read on a task you can't see quietly does nothing.
    assert (await outsider.post("/api/v1/comments/read", json={"taskId": copy})).status_code == 200
    # The admin may read any task; the creator theirs; the assignee theirs.
    assert (await admin.get("/api/v1/comments", params={"taskId": master})).status_code == 200
    worker = await household.client_for(wren)
    assert (await worker.get("/api/v1/comments", params={"taskId": master})).status_code == 200, (
        "the master carries the assignee too"
    )
    await outsider.aclose()
    await worker.aclose()
    await admin.aclose()


async def test_validation_and_attachments(app, household):
    owner, wren, _, _, copy, admin = await _job(app, household)
    worker = await household.client_for(wren)

    async def err(*args):
        r = await _post(worker, copy, *args)
        return r.status_code, r.json()["message"]

    assert await err("   ") == (422, "Comment cannot be empty")
    assert await err("x" * 2001) == (422, "Comment is too long (max 2000 characters)")
    assert await err("ok", ["m"] * 21) == (422, "Invalid attachments")
    mine = await add_media_row(app, copy, wren, thumbnail_url="t")
    admins = await add_media_row(app, copy, owner, role="instruction")
    other_task = await make_task(app, owner, "Other", assigned_to_user_id=wren)
    elsewhere = await add_media_row(app, other_task, wren)
    assert await err("look", [admins]) == (422, "Invalid attachments")
    assert await err("look", [elsewhere]) == (422, "Invalid attachments")
    assert await err("look", ["nope"]) == (422, "Invalid attachments")

    r = await _post(worker, copy, "Done, see photo", [mine, mine])
    assert r.status_code == 201
    async with tx(app) as s:
        row = (await s.execute(select(TaskCommentRow))).scalar_one()
    assert row.media_ids == [mine]
    thread = (await admin.get("/api/v1/comments", params={"taskId": copy})).json()
    assert thread[0]["media"] == [
        {
            "id": mine,
            "url": f"/api/v1/media/{mine}",
            "thumbnailUrl": f"/api/v1/media/{mine}?thumb=1",
            "kind": "photo",
        }
    ]
    await worker.aclose()
    await admin.aclose()


async def test_read_markers(app, household):
    owner, wren, _, _, copy, admin = await _job(app, household)
    worker = await household.client_for(wren)
    await _post(worker, copy, "From Wren")
    await _post(admin, copy, "From Owner")

    def by_body(thread):
        return {c["body"]: c["readAt"] for c in thread}

    # Reading the thread doesn't mark anything; the explicit call does.
    assert by_body((await admin.get("/api/v1/comments", params={"taskId": copy})).json()) == {
        "From Wren": None,
        "From Owner": None,
    }
    assert (await admin.post("/api/v1/comments/read", json={"taskId": copy})).status_code == 200
    marks = by_body((await admin.get("/api/v1/comments", params={"taskId": copy})).json())
    assert marks["From Wren"] is not None and marks["From Owner"] is None
    assert marks["From Wren"].startswith("2026-07-15T17:00:00")

    await worker.post("/api/v1/comments/read", json={"taskId": copy})
    marks = by_body((await worker.get("/api/v1/comments", params={"taskId": copy})).json())
    assert marks["From Owner"] is not None
    r = await worker.post("/api/v1/comments/read", json={"taskId": ""})
    assert r.status_code == 422 and r.json()["message"] == "Missing task id"
    await worker.aclose()
    await admin.aclose()
