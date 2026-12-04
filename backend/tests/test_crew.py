"""Assignment, the worker's jobs and earnings, and payments, over the real API."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.adapters.sql.tables import ListRow, PaymentRow, TagRow, TaskTagRow

from .conftest import OTHER_TENANT, PERSONA, TENANT, tx
from .crew_helpers import (
    add_media_row,
    audit_actions,
    clear_sent,
    make_task,
    make_team,
    sent,
    task_row,
    tasks_where,
    update_task,
)

pytestmark = pytest.mark.anyio


async def _crew(household):
    owner = await household.person("Owner", "admin", email="owner@example.com")
    wren = await household.person("Wren", payment_method="venmo", payment_handle="@wren")
    sol = await household.person("Sol")
    return owner, wren, sol


async def _assign(c, task_id: str, **body):
    return await c.post("/api/v1/assignments", json={"taskId": task_id, **body})


# ---------------------------------------------------------------- assignment


async def test_assign_to_a_person_makes_a_linked_copy(app, household):
    owner, wren, _ = await _crew(household)
    master = await make_task(
        app,
        owner,
        notes="Front and back",
        value_cents=2000,
        due_date=date(2026, 7, 20),
        recurrence_rule="weekly",
        photo_required=False,
    )
    admin = await household.client_for(owner)
    r = await _assign(admin, master, userId=wren, instructions="  Bag the clippings ")
    assert r.status_code == 200, r.text
    copy_id = r.json()["assignedTaskId"]

    copy = await task_row(app, copy_id)
    assert copy.source_task_id == master and copy.status == "assigned"
    assert copy.assigned_to_user_id == wren and copy.created_by == owner
    assert copy.notes == "Front and back\n\nBag the clippings"
    assert copy.value_cents == 2000 and copy.due_date == date(2026, 7, 20)
    assert copy.recurrence_rule is None, "recurrence stays on the master"
    async with tx(app) as s:
        lst = await s.get(ListRow, copy.list_id)
    assert (lst.type, lst.owner_user_id, lst.name) == ("personal", wren, "My Jobs")

    m = await task_row(app, master)
    assert (m.status, m.assigned_to_user_id, m.notes) == ("assigned", wren, "Front and back")
    assert sent(app) == [
        {
            "user_id": wren,
            "title": "New job: Mow lawn",
            "body": "Pays $20",
            "url": f"/jobs/{copy_id}",
        }
    ]
    assert "task.assigned" in await audit_actions(app)

    # One live copy at a time.
    r = await _assign(admin, master, userId=wren)
    assert r.status_code == 409 and r.json()["message"] == "Already assigned — unassign first"
    await admin.aclose()


async def test_assign_overrides_and_validation(app, household):
    owner, wren, sol = await _crew(household)
    master = await make_task(app, owner, value_cents=1500, photo_required=False)
    admin = await household.client_for(owner)

    async def err(**body):
        r = await _assign(admin, master, **body)
        return r.status_code, r.json()["message"]

    assert await err(userId=wren, teamId="t") == (422, "Pick exactly one person or team")
    assert await err() == (422, "Pick exactly one person or team")
    assert await err(userId=wren, dueDate="7/20") == (422, "Date must be YYYY-MM-DD")
    assert await err(userId="nobody") == (404, "Assignee not found")
    assert await err(teamId="nope") == (404, "Team not found")
    assert (await _assign(admin, "missing", userId=wren)).status_code == 404

    # A member can't hand out work.
    member = await household.client_for(sol)
    assert (await _assign(member, master, userId=wren)).status_code == 403

    # null clears the value; photoRequired overrides; no value means no "Pays".
    r = await _assign(admin, master, userId=wren, valueCents=None, photoRequired=True)
    copy = await task_row(app, r.json()["assignedTaskId"])
    assert copy.value_cents is None and copy.photo_required is True
    assert sent(app)[-1]["body"] == "Check the details in Stax"
    await admin.aclose()
    await member.aclose()


async def test_deactivated_people_and_other_households_are_out_of_reach(app, household):
    owner, wren, _ = await _crew(household)
    gone = await household.person("Gone")
    await household.person("x")
    from app.adapters.sql.tables import UserRow

    async with tx(app) as s:
        (await s.get(UserRow, gone)).deactivated_at = app.state.container.clock.now()
    mine = await make_task(app, owner)
    theirs = await make_task(app, owner, tenant_id=OTHER_TENANT)
    admin = await household.client_for(owner)
    assert (await _assign(admin, mine, userId=gone)).json()["message"] == "Assignee not found"
    r = await _assign(admin, theirs, userId=wren)
    assert r.status_code == 404, "a task in another tenant is absent, not forbidden"
    await admin.aclose()


async def test_assign_to_a_team_notifies_every_member(app, household):
    owner, wren, sol = await _crew(household)
    team = await make_team(app, "Yard crew", [wren, sol])
    master = await make_task(app, owner, value_cents=3000)
    admin = await household.client_for(owner)
    r = await _assign(admin, master, teamId=team)
    copy = await task_row(app, r.json()["assignedTaskId"])
    assert copy.assigned_team_id == team and copy.assigned_to_user_id is None
    async with tx(app) as s:
        lst = await s.get(ListRow, copy.list_id)
    assert (lst.type, lst.team_id, lst.name) == ("team", team, "Yard crew")
    assert {n["user_id"] for n in sent(app)} == {wren, sol}

    # Either member sees it on their board.
    for uid in (wren, sol):
        c = await household.client_for(uid)
        board = (await c.get("/api/v1/jobs")).json()
        assert [t["id"] for t in board["today"]] == [copy.id]
        await c.aclose()
    await admin.aclose()


async def test_unassign_removes_the_copy(app, household):
    owner, wren, _ = await _crew(household)
    master = await make_task(app, owner)
    admin = await household.client_for(owner)
    copy_id = (await _assign(admin, master, userId=wren)).json()["assignedTaskId"]
    r = await admin.delete(f"/api/v1/assignments/{master}")
    assert r.status_code == 200
    assert (await task_row(app, copy_id)).deleted_at is not None
    m = await task_row(app, master)
    assert (m.status, m.assigned_to_user_id) == ("backlog", None)
    worker = await household.client_for(wren)
    assert (await worker.get(f"/api/v1/jobs/{copy_id}")).status_code == 404
    # And it can be assigned again.
    assert (await _assign(admin, master, userId=wren)).status_code == 200
    await admin.aclose()
    await worker.aclose()


async def test_split_team_task_into_individual_jobs(app, household):
    owner, wren, sol = await _crew(household)
    outsider = await household.person("Outsider")
    team = await make_team(app, "Crew", [wren, sol])
    master = await make_task(app, owner, value_cents=1000, kind="work")
    async with tx(app) as s:
        tag = TagRow(name="yard", tenant_id=TENANT, persona_id=PERSONA)
        s.add(tag)
        await s.flush()
        s.add(TaskTagRow(task_id=master, tag_id=tag.id))
    admin = await household.client_for(owner)
    team_copy = (await _assign(admin, master, teamId=team)).json()["assignedTaskId"]

    r = await admin.post(f"/api/v1/assignments/{master}/split", json={"userIds": [outsider]})
    assert r.status_code == 422
    assert r.json()["message"] == "Pick at least one member of this team"

    r = await admin.post(
        f"/api/v1/assignments/{master}/split", json={"userIds": [wren, sol, outsider, wren]}
    )
    assert r.json() == {"created": 2}
    assert (await task_row(app, master)).deleted_at is not None
    assert (await task_row(app, team_copy)).deleted_at is not None

    from app.adapters.sql.tables import TaskRow

    copies = await tasks_where(
        app, TaskRow.source_task_id.is_not(None), TaskRow.deleted_at.is_(None)
    )
    assert sorted(c.assigned_to_user_id for c in copies) == sorted([wren, sol])
    new_masters = {c.source_task_id for c in copies}
    async with tx(app) as s:
        tagged = set(
            (await s.execute(select(TaskTagRow.task_id).where(TaskTagRow.task_id.in_(new_masters))))
            .scalars()
            .all()
        )
    assert tagged == new_masters, "each new task keeps the tags"

    # Not a team task any more.
    one = next(iter(new_masters))
    r = await admin.post(f"/api/v1/assignments/{one}/split", json={"userIds": [wren]})
    assert r.status_code == 409 and r.json()["message"] == "This task isn't assigned to a team"
    await admin.aclose()


# ---------------------------------------------------------------- jobs


async def test_job_lifecycle_mirrors_to_master_and_needs_proof(app, household):
    owner, wren, _ = await _crew(household)
    master = await make_task(app, owner, value_cents=2000, photo_required=True)
    admin = await household.client_for(owner)
    copy_id = (await _assign(admin, master, userId=wren)).json()["assignedTaskId"]
    clear_sent(app)
    worker = await household.client_for(wren)

    assert (await worker.post(f"/api/v1/jobs/{copy_id}/reopen")).json()["message"] == (
        "Only finished jobs can be reopened"
    )
    assert (await worker.post(f"/api/v1/jobs/{copy_id}/start")).status_code == 200
    assert (await task_row(app, master)).status == "in_progress"
    r = await worker.post(f"/api/v1/jobs/{copy_id}/start")
    assert r.status_code == 409
    assert r.json()["message"] == "Job can't be started from its current state"

    r = await worker.post(f"/api/v1/jobs/{copy_id}/complete", json={"note": "done"})
    assert r.status_code == 409 and r.json()["message"] == "Add a proof photo first"
    # Instruction media doesn't count as proof.
    await add_media_row(app, copy_id, owner, role="instruction")
    assert (await worker.post(f"/api/v1/jobs/{copy_id}/complete")).status_code == 409
    await add_media_row(app, copy_id, wren, role="proof")

    long_note = "x" * 2001
    r = await worker.post(f"/api/v1/jobs/{copy_id}/complete", json={"note": long_note})
    assert r.json()["message"] == "Note is too long (max 2000 characters)"
    r = await worker.post(f"/api/v1/jobs/{copy_id}/complete", json={"note": "  Gate was open "})
    assert r.status_code == 200
    copy = await task_row(app, copy_id)
    now = app.state.container.clock.now()
    assert copy.status == "done" and copy.notes == "Gate was open"
    m = await task_row(app, master)
    assert m.status == "done" and m.completed_at.replace(tzinfo=None) == now.replace(tzinfo=None)
    assert sent(app) == [
        {
            "user_id": owner,
            "title": "✓ Mow lawn",
            "body": "Wren finished — $20 pending review",
            "url": f"/tasks/{master}",
        }
    ]

    # Reopen: the copy goes back to in progress; the master never moves backward.
    assert (await worker.post(f"/api/v1/jobs/{copy_id}/reopen")).status_code == 200
    copy = await task_row(app, copy_id)
    assert copy.status == "in_progress" and copy.completed_at is None
    assert (await task_row(app, master)).status == "done"
    actions = await audit_actions(app)
    for a in ("job.started", "job.completed", "job.reopened", "task.status_changed"):
        assert a in actions
    await admin.aclose()
    await worker.aclose()


async def test_who_may_see_and_act_on_a_job(app, household):
    owner, wren, sol = await _crew(household)
    mate = await household.person("Mate")
    team = await make_team(app, "Crew", [mate])
    admin = await household.client_for(owner)
    direct = (await _assign(admin, await make_task(app, owner), userId=wren)).json()[
        "assignedTaskId"
    ]
    team_job = (await _assign(admin, await make_task(app, owner, "Rake"), teamId=team)).json()[
        "assignedTaskId"
    ]
    worker, outsider, teammate = (
        await household.client_for(wren),
        await household.client_for(sol),
        await household.client_for(mate),
    )

    assert (await worker.get(f"/api/v1/jobs/{direct}")).json()["title"] == "Mow lawn"
    assert (await teammate.get(f"/api/v1/jobs/{team_job}")).status_code == 200
    # The job page is the worker's: an outsider and the admin both get a 404 there...
    for c, job in ((outsider, direct), (admin, direct), (worker, team_job)):
        r = await c.get(f"/api/v1/jobs/{job}")
        assert r.status_code == 404 and r.json()["message"] == "Job not found"
    # ...but the admin may still act on it, and the outsider may not.
    r = await outsider.post(f"/api/v1/jobs/{direct}/start")
    assert r.status_code == 404 and r.json()["message"] == "Job not found"
    assert (await admin.post(f"/api/v1/jobs/{direct}/start")).status_code == 200
    assert (await teammate.post(f"/api/v1/jobs/{team_job}/start")).status_code == 200
    r = await outsider.post(f"/api/v1/jobs/{team_job}/mirror")
    assert r.status_code == 403 and r.json()["message"] == "Not your task"
    # Not signed in at all.
    from .conftest import client

    async with client(app) as anon:
        assert (await anon.get("/api/v1/jobs")).status_code == 401
    for c in (admin, worker, outsider, teammate):
        await c.aclose()


async def test_job_board_buckets_and_order(app, household):
    owner, wren, _ = await _crew(household)
    clock = app.state.container.clock
    today = clock.today()
    now = clock.now()
    personal = None
    admin = await household.client_for(owner)

    async def job(title: str, **cols) -> str:
        nonlocal personal
        copy = (await _assign(admin, await make_task(app, owner, title), userId=wren)).json()[
            "assignedTaskId"
        ]
        await update_task(app, copy, **cols)
        return copy

    overdue = await job("Overdue", due_date=today - timedelta(days=2))
    undated = await job("Undated")
    due_today = await job("Due today", due_date=today, status="in_progress")
    later = await job("Later", due_date=today + timedelta(days=3))
    soon = await job("Soon", due_date=today + timedelta(days=1))
    recent = await job("Recent", status="done", completed_at=now - timedelta(days=2))
    newer = await job("Newer", status="done", completed_at=now - timedelta(hours=1))
    await job("Old", status="done", completed_at=now - timedelta(days=8))
    await job("Verified", status="verified", completed_at=now - timedelta(days=1))

    worker = await household.client_for(wren)
    board = (await worker.get("/api/v1/jobs")).json()
    ids = {k: [t["id"] for t in v] for k, v in board.items()}
    assert ids["today"] == [due_today, overdue, undated]
    assert ids["upcoming"] == [soon, later]
    assert ids["done"] == [newer, recent]
    first = board["today"][1]
    assert first["urgency"]["tier"] == "late-1" and first["urgency"]["daysLate"] == 2
    await admin.aclose()
    await worker.aclose()


# ---------------------------------------------------------------- earnings & payments


async def test_earnings_in_cents(app, household):
    owner, wren, _ = await _crew(household)
    now = app.state.container.clock.now()
    admin = await household.client_for(owner)

    async def job(value, **cols):
        copy = (await _assign(admin, await make_task(app, owner), userId=wren)).json()
        await update_task(app, copy["assignedTaskId"], value_cents=value, **cols)
        # A fresh master each time, so the "one live copy" rule doesn't bite.

    await job(1500, status="done", completed_at=now - timedelta(days=1))
    await job(505, status="verified", completed_at=now - timedelta(days=2))
    await job(None, status="done", completed_at=now)
    await job(1000, status="paid", completed_at=now - timedelta(days=10))
    await job(700, status="paid", completed_at=now - timedelta(days=40))
    await job(9999, status="in_progress")

    worker = await household.client_for(wren)
    e = (await worker.get("/api/v1/jobs/earnings")).json()
    assert e["pending"]["totalCents"] == 2005 and len(e["pending"]["tasks"]) == 3
    assert e["paid"]["totalCents"] == 1700 and e["paid"]["last30Cents"] == 1000
    assert [t["valueCents"] for t in e["paid"]["tasks"]] == [1000, 700]
    await admin.aclose()
    await worker.aclose()


async def test_mark_paid_records_a_payment(app, household):
    owner, wren, sol = await _crew(household)
    admin = await household.client_for(owner)
    jobs = []
    for value, status in ((1250, "done"), (750, "verified"), (400, "in_progress")):
        master = await make_task(app, owner, value_cents=value)
        copy = (await _assign(admin, master, userId=wren)).json()["assignedTaskId"]
        await update_task(app, copy, status=status)
        await update_task(app, master, status=status)
        jobs.append((master, copy))
    sols = (await _assign(admin, await make_task(app, owner), userId=sol)).json()["assignedTaskId"]
    await update_task(app, sols, status="done")
    clear_sent(app)

    async def pay(c, **body):
        return await c.post("/api/v1/payments", json={"payeeId": wren, **body})

    worker = await household.client_for(wren)
    assert (await pay(worker, taskIds=[jobs[0][1]])).status_code == 403
    r = await pay(admin, taskIds=[])
    assert r.status_code == 422 and r.json()["message"] == "Pick at least one job"
    r = await pay(admin, taskIds=[jobs[2][1]])
    assert r.status_code == 409 and r.json()["message"] == "“Mow lawn” isn't finished yet"
    r = await pay(admin, taskIds=[sols])
    assert r.status_code == 422, "someone else's job can't be paid to Wren"
    r = await pay(admin, taskIds=[jobs[0][1]], method="bitcoin")
    assert r.status_code == 422 and r.json()["message"] == "Pick how you paid"

    r = await pay(admin, taskIds=[jobs[0][1], jobs[1][1]], note="Thanks!")
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["amountCents"] == 2000 and p["method"] == "venmo" and p["status"] == "sent"
    assert p["payerName"] == "Owner" and p["payeeName"] == "Wren"
    assert sorted(p["coversTaskIds"]) == sorted([jobs[0][1], jobs[1][1]])
    for master, copy in jobs[:2]:
        assert (await task_row(app, copy)).status == "paid"
        assert (await task_row(app, master)).status == "paid"
    assert (await task_row(app, jobs[2][0])).status == "in_progress"
    assert sent(app) == [
        {
            "user_id": wren,
            "title": "💸 You got paid $20",
            "body": "2 jobs — venmo",
            "url": "/jobs/earnings",
        }
    ]
    async with tx(app) as s:
        row = (await s.execute(select(PaymentRow))).scalar_one()
    assert (row.payer_id, row.payee_id, row.amount_cents) == (owner, wren, 2000)
    # Paid jobs can't be paid twice.
    assert (await pay(admin, taskIds=[jobs[0][1]])).status_code == 409

    e = (await worker.get("/api/v1/jobs/earnings")).json()
    assert e["paid"]["totalCents"] == 2000 and e["pending"]["totalCents"] == 0
    assert [x["id"] for x in (await worker.get("/api/v1/payments")).json()] == [p["id"]]
    other = await household.client_for(sol)
    assert (await other.get("/api/v1/payments")).json() == []
    assert len((await admin.get("/api/v1/payments")).json()) == 1
    for c in (admin, worker, other):
        await c.aclose()
