"""The Pool: the board, claims and their guards, approval and decline."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.adapters.sql.tables import PoolClaimRow, TaskRow

from .conftest import tx
from .crew_helpers import clear_sent, make_task, sent, task_row, tasks_where, update_task

pytestmark = pytest.mark.anyio


async def _setup(app, household):
    owner = await household.person("Owner", "admin", email="owner@example.com")
    wren = await household.person("Wren")
    sol = await household.person("Sol")
    a = await make_task(app, owner, "Wash car", kind="pool", value_cents=1000)
    b = await make_task(app, owner, "Weed beds", kind="pool", value_cents=2000)
    return owner, wren, sol, a, b


async def test_board_shows_open_pool_jobs_in_order(app, household):
    owner, wren, _, a, b = await _setup(app, household)
    today = app.state.container.clock.today()
    await make_task(app, owner, "Soon", kind="pool", due_date=today + timedelta(days=1))
    await make_task(app, owner, "Not pool")
    await make_task(app, owner, "Taken", kind="pool", assigned_to_user_id=wren)
    await make_task(app, owner, "Started", kind="pool", status="in_progress")
    gone = await make_task(app, owner, "Gone", kind="pool")
    await update_task(app, gone, deleted_at=app.state.container.clock.now())
    c = await household.client_for(wren)
    titles = [t["title"] for t in (await c.get("/api/v1/pool/tasks")).json()]
    # Due date first (none last), then the higher value.
    assert titles == ["Soon", "Weed beds", "Wash car"]
    await c.aclose()


async def test_claim_holds_jobs_and_tells_the_admins(app, household):
    owner, wren, sol, a, b = await _setup(app, household)
    second_admin = await household.person("Co", "admin")
    worker = await household.client_for(wren)
    r = await worker.post(
        "/api/v1/pool/claims", json={"taskIds": [a, b, a], "message": "  I can do Saturday  "}
    )
    assert r.status_code == 201, r.text
    claim_id = r.json()["claimId"]
    note = {
        "title": "🙋 Wren wants 2 jobs",
        "body": '$30 — "I can do Saturday"',
        "url": "/pool",
    }
    assert sorted(sent(app), key=lambda n: n["user_id"]) == sorted(
        [{"user_id": owner, **note}, {"user_id": second_admin, **note}],
        key=lambda n: n["user_id"],
    )

    # Held: off the board, and nobody else can ask for them.
    assert (await worker.get("/api/v1/pool/tasks")).json() == []
    assert sorted((await worker.get("/api/v1/pool/held")).json()) == sorted([a, b])
    mine = (await worker.get("/api/v1/pool/claims/mine")).json()
    assert [(c["id"], c["status"], c["totalCents"]) for c in mine] == [(claim_id, "pending", 3000)]
    assert [t["title"] for t in mine[0]["tasks"]] == ["Wash car", "Weed beds"]

    other = await household.client_for(sol)
    r = await other.post("/api/v1/pool/claims", json={"taskIds": [a]})
    assert r.status_code == 409
    assert r.json()["message"] == (
        "Someone else already requested one of those jobs — refresh and try again"
    )
    # One pending claim per person.
    c = await make_task(app, owner, "Sweep", kind="pool")
    r = await worker.post("/api/v1/pool/claims", json={"taskIds": [c]})
    assert r.status_code == 409 and r.json()["message"] == "You already have a pending request"
    await worker.aclose()
    await other.aclose()


async def test_claim_guards(app, household):
    owner, wren, _, a, _b = await _setup(app, household)
    plain = await make_task(app, owner, "Not pool")
    c = await household.client_for(wren)

    async def err(**body):
        r = await c.post("/api/v1/pool/claims", json=body)
        return r.status_code, r.json()["message"]

    assert await err(taskIds=[]) == (422, "Pick at least one job")
    assert await err(taskIds=[f"t{i}" for i in range(11)]) == (422, "Max 10 jobs per request")
    assert await err(taskIds=[a], message="x" * 501) == (
        422,
        "Keep the note under 500 characters",
    )
    assert await err(taskIds=[a, plain]) == (
        409,
        "Some of those jobs aren't available anymore — refresh and try again",
    )
    async with tx(app) as s:
        assert (await s.execute(select(PoolClaimRow))).first() is None
    await c.aclose()


async def test_approve_assigns_what_is_still_available(app, household):
    owner, wren, _, a, b = await _setup(app, household)
    worker = await household.client_for(wren)
    claim_id = (await worker.post("/api/v1/pool/claims", json={"taskIds": [a, b]})).json()[
        "claimId"
    ]
    # Only an admin approves or sees the queue.
    assert (await worker.post(f"/api/v1/pool/claims/{claim_id}/approve")).status_code == 403
    assert (await worker.get("/api/v1/pool/claims/pending")).status_code == 403

    # One job vanished while the claim sat pending.
    await update_task(app, b, deleted_at=app.state.container.clock.now())
    clear_sent(app)
    admin = await household.client_for(owner)
    assert [c["id"] for c in (await admin.get("/api/v1/pool/claims/pending")).json()] == [claim_id]
    r = await admin.post(f"/api/v1/pool/claims/{claim_id}/approve")
    assert r.status_code == 200, r.text

    copies = await tasks_where(app, TaskRow.source_task_id == a)
    assert len(copies) == 1 and copies[0].assigned_to_user_id == wren
    assert (await task_row(app, a)).status == "assigned"
    mine = (await worker.get("/api/v1/pool/claims/mine")).json()[0]
    assert mine["status"] == "approved"
    assert mine["responseMessage"] == "Approved 1 of 2 — 1 job no longer available"
    assert sent(app)[-1] == {
        "user_id": wren,
        "title": "✅ You got 1 job",
        "body": "Check your Jobs list",
        "url": "/jobs",
    }
    board = (await worker.get("/api/v1/jobs")).json()
    assert [t["title"] for t in board["today"]] == ["Wash car"]

    r = await admin.post(f"/api/v1/pool/claims/{claim_id}/approve")
    assert r.status_code == 409 and r.json()["message"] == "Request already resolved"
    await admin.aclose()
    await worker.aclose()


async def test_approve_with_nothing_left_and_decline(app, household):
    owner, wren, sol, a, b = await _setup(app, household)
    worker = await household.client_for(wren)
    admin = await household.client_for(owner)
    claim_id = (await worker.post("/api/v1/pool/claims", json={"taskIds": [a]})).json()["claimId"]
    await update_task(app, a, kind="work")
    r = await admin.post(f"/api/v1/pool/claims/{claim_id}/approve")
    assert r.status_code == 409
    assert r.json()["message"] == (
        "None of those jobs are still available — decline the request instead"
    )

    r = await admin.post(f"/api/v1/pool/claims/{claim_id}/decline", json={"reply": "x" * 501})
    assert r.json()["message"] == "Keep the reply under 500 characters"
    clear_sent(app)
    r = await admin.post(f"/api/v1/pool/claims/{claim_id}/decline", json={"reply": " Next week "})
    assert r.status_code == 200
    assert sent(app) == [
        {"user_id": wren, "title": "Not this time", "body": "Next week", "url": "/pool"}
    ]
    mine = (await worker.get("/api/v1/pool/claims/mine")).json()[0]
    assert (mine["status"], mine["responseMessage"]) == ("declined", "Next week")

    # A declined claim frees the person to ask again; a bare decline has a default body.
    claim2 = (await worker.post("/api/v1/pool/claims", json={"taskIds": [b]})).json()["claimId"]
    await admin.post(f"/api/v1/pool/claims/{claim2}/decline")
    assert sent(app)[-1]["body"] == "Try again another day"
    await admin.aclose()
    await worker.aclose()


async def test_cancel_is_the_claimers_own(app, household):
    owner, wren, sol, a, _ = await _setup(app, household)
    worker = await household.client_for(wren)
    other = await household.client_for(sol)
    claim_id = (await worker.post("/api/v1/pool/claims", json={"taskIds": [a]})).json()["claimId"]
    r = await other.post(f"/api/v1/pool/claims/{claim_id}/cancel")
    assert r.status_code == 403 and r.json()["message"] == "Not your request"
    assert (await other.post("/api/v1/pool/claims/nope/cancel")).status_code == 404
    assert (await worker.post(f"/api/v1/pool/claims/{claim_id}/cancel")).status_code == 200
    r = await worker.post(f"/api/v1/pool/claims/{claim_id}/cancel")
    assert r.status_code == 409 and r.json()["message"] == "Request already resolved"
    # Back on the board.
    assert a in [t["id"] for t in (await other.get("/api/v1/pool/tasks")).json()]
    await worker.aclose()
    await other.aclose()
