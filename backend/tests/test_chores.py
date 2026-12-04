"""Chores and allowance: the Family circle, recurrence, undo, tallies in cents."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.adapters.sql.tables import TaskOccurrenceRow, TaskRow, TaskTagRow

from .conftest import tx
from .crew_helpers import (
    audit_actions,
    clear_sent,
    make_team,
    sent,
    task_row,
    tasks_where,
    update_task,
)

pytestmark = pytest.mark.anyio


async def _family(app, household):
    mom = await household.person("Mom", "admin", email="owner@example.com")
    kid = await household.person("Kid")
    teen = await household.person("Teen")
    stranger = await household.person("Stranger")
    await make_team(app, "Family", [kid, teen], is_family=True)
    return mom, kid, teen, stranger


async def _add(c, text: str) -> str:
    r = await c.post("/api/v1/chores", json={"input": text})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_family_only(app, household):
    mom, kid, _, stranger = await _family(app, household)
    out = await household.client_for(stranger)
    for call in (
        out.get("/api/v1/chores"),
        out.get("/api/v1/chores/allowance"),
        out.post("/api/v1/chores", json={"input": "Dishes"}),
    ):
        r = await call
        assert r.status_code == 403 and r.json()["message"] == "Family only"
    fam = (await out.get("/api/v1/chores/family")).json()
    assert fam["isMember"] is False
    assert [m["name"] for m in fam["members"]] == ["Mom", "Kid", "Teen"]
    assert fam["ownerIds"] == [mom]
    assert (await out.get(f"/api/v1/chores/family/membership/{kid}")).json() == {"member": True}
    assert (await out.get(f"/api/v1/chores/family/membership/{mom}")).json() == {"member": True}
    await out.aclose()


async def test_admin_is_family_even_before_the_circle_exists(app, household):
    mom = await household.person("Mom", "admin")
    c = await household.client_for(mom)
    assert (await c.get("/api/v1/chores")).json() == []
    chore = await _add(c, "Water plants")
    row = await task_row(app, chore)
    assert row.kind == "chore"
    await c.aclose()


async def test_add_parses_quick_add(app, household):
    _, kid, _, _ = await _family(app, household)
    c = await household.client_for(kid)
    chore = await _add(c, "Feed cat @pets !p1 $2 #daily-care every:day due:today")
    row = await task_row(app, chore)
    assert (row.title, row.kind, row.category, row.priority) == ("Feed cat", "chore", "pets", "p1")
    assert row.value_cents == 200 and row.recurrence_rule == "daily"
    assert row.series_id == chore and row.due_date == date(2026, 7, 15)
    async with tx(app) as s:
        assert len((await s.execute(select(TaskTagRow).where(TaskTagRow.task_id == chore))).all())
    for text, msg in (
        ("   ", "Chore needs a title"),
        ("$5 #x", "Chore needs a title"),
        ("x" * 1001, "That's a bit long"),
    ):
        r = await c.post("/api/v1/chores", json={"input": text})
        assert r.status_code == 422 and r.json()["message"] == msg
    one_off = await _add(c, "Clean room")
    assert (await task_row(app, one_off)).series_id is None
    await c.aclose()


async def test_completing_a_recurring_chore_spawns_the_next(app, household):
    mom, kid, _, _ = await _family(app, household)
    c = await household.client_for(kid)
    chore = await _add(c, "Feed cat $2 #pets every:day due:today")
    clear_sent(app)
    r = await c.post(f"/api/v1/chores/{chore}/complete")
    assert r.status_code == 200
    spawned = r.json()["spawnedTaskId"]

    done = await task_row(app, chore)
    assert (done.status, done.completed_by_user_id) == ("done", kid)
    nxt = await task_row(app, spawned)
    assert nxt.due_date == date(2026, 7, 16) and nxt.series_id == chore
    assert (nxt.source_task_id, nxt.status, nxt.recurrence_rule) == (None, "backlog", "daily")
    async with tx(app) as s:
        tags = (await s.execute(select(TaskTagRow).where(TaskTagRow.task_id == spawned))).all()
        occ = (await s.execute(select(TaskOccurrenceRow))).scalar_one()
    assert len(tags) == 1
    assert (occ.task_id, occ.due_date, occ.was_late) == (chore, date(2026, 7, 15), False)
    assert sent(app) == [
        {
            "user_id": mom,
            "title": "🧹 Feed cat done",
            "body": "Kid — $2 to allowance",
            "url": "/chores",
        }
    ]
    r = await c.post(f"/api/v1/chores/{chore}/complete")
    assert r.status_code == 409 and r.json()["message"] == "Already done"
    assert "chore.completed" in await audit_actions(app)
    await c.aclose()


async def test_late_chore_is_logged_late_and_keeps_its_cadence(app, household):
    _, kid, _, _ = await _family(app, household)
    c = await household.client_for(kid)
    chore = await _add(c, "Trash every:week due:2026-07-10")
    spawned = (await c.post(f"/api/v1/chores/{chore}/complete")).json()["spawnedTaskId"]
    assert (await task_row(app, spawned)).due_date == date(2026, 7, 17)
    async with tx(app) as s:
        assert (await s.execute(select(TaskOccurrenceRow.was_late))).scalar_one() is True
    # A chore with no value accrues nothing, so nobody is told.
    assert sent(app) == []
    await c.aclose()


async def test_undo_window(app, household):
    mom, kid, teen, _ = await _family(app, household)
    clock = app.state.container.clock
    kid_c, teen_c, mom_c = (
        await household.client_for(kid),
        await household.client_for(teen),
        await household.client_for(mom),
    )
    chore = await _add(kid_c, "Dishes $1")
    r = await kid_c.post(f"/api/v1/chores/{chore}/undo")
    assert r.status_code == 409 and r.json()["message"] == "Not done yet"
    await kid_c.post(f"/api/v1/chores/{chore}/complete")
    r = await teen_c.post(f"/api/v1/chores/{chore}/undo")
    assert r.status_code == 403 and r.json()["message"] == "Undo window has passed"
    assert (await kid_c.post(f"/api/v1/chores/{chore}/undo")).status_code == 200
    row = await task_row(app, chore)
    assert (row.status, row.completed_at, row.completed_by_user_id) == ("backlog", None, None)

    await kid_c.post(f"/api/v1/chores/{chore}/complete")
    clock.at += timedelta(minutes=11)
    assert (await kid_c.post(f"/api/v1/chores/{chore}/undo")).status_code == 403
    assert (await mom_c.post(f"/api/v1/chores/{chore}/undo")).status_code == 200

    await kid_c.post(f"/api/v1/chores/{chore}/complete")
    await update_task(app, chore, status="paid")
    r = await mom_c.post(f"/api/v1/chores/{chore}/undo")
    assert r.status_code == 409 and r.json()["message"] == "Already paid out"
    for c in (kid_c, teen_c, mom_c):
        await c.aclose()


async def test_delete_quiet_and_urgent(app, household):
    mom, kid, _, _ = await _family(app, household)
    kid_c, mom_c = await household.client_for(kid), await household.client_for(mom)
    chore = await _add(kid_c, "Vacuum")
    r = await kid_c.delete(f"/api/v1/chores/{chore}")
    assert r.status_code == 403 and r.json()["message"] == "Only an admin can delete chores"

    assert (await kid_c.post(f"/api/v1/chores/{chore}/quiet")).status_code == 200
    assert (await task_row(app, chore)).quieted_on == date(2026, 7, 15)
    r = await kid_c.post(f"/api/v1/chores/{chore}/urgent", json={"urgent": True})
    assert r.status_code == 200 and (await task_row(app, chore)).urgent is True

    assert (await mom_c.delete(f"/api/v1/chores/{chore}")).status_code == 200
    assert (await kid_c.get("/api/v1/chores")).json() == []
    r = await kid_c.post(f"/api/v1/chores/{chore}/complete")
    assert r.status_code == 404 and r.json()["message"] == "Chore not found"
    # A non-chore task can't be worked through the chores endpoints.
    from .crew_helpers import make_task

    work = await make_task(app, mom, "Not a chore")
    assert (await kid_c.post(f"/api/v1/chores/{work}/complete")).status_code == 404
    await kid_c.aclose()
    await mom_c.aclose()


async def test_chore_list_order_and_done_window(app, household):
    _, kid, _, _ = await _family(app, household)
    clock = app.state.container.clock
    c = await household.client_for(kid)
    undated = await _add(c, "Undated")
    later = await _add(c, "Later due:2026-07-20")
    sooner = await _add(c, "Sooner due:2026-07-16")
    old = await _add(c, "Old")
    fresh = await _add(c, "Fresh")
    await update_task(app, old, status="done", completed_at=clock.now() - timedelta(days=8))
    await c.post(f"/api/v1/chores/{fresh}/complete")
    rows = (await c.get("/api/v1/chores")).json()
    assert [r["id"] for r in rows] == [sooner, later, undated, fresh]
    assert rows[-1]["completedByName"] == "Kid" and rows[-1]["completedByUserId"] == kid
    assert rows[0]["completedByName"] is None
    await c.aclose()


async def test_allowance_tallies_in_cents(app, household):
    mom, kid, teen, _ = await _family(app, household)
    leaver = await household.person("Leaver")
    clock = app.state.container.clock
    kid_c = await household.client_for(kid)
    a = await _add(kid_c, "Dishes $1.25")
    b = await _add(kid_c, "Laundry $3")
    await kid_c.post(f"/api/v1/chores/{a}/complete")
    await kid_c.post(f"/api/v1/chores/{b}/complete")
    # Earned 40 days ago: counts all-time, not in the last 30 days.
    await update_task(app, b, completed_at=clock.now() - timedelta(days=40))
    # Someone who has since left the circle keeps their row.
    old = await _add(kid_c, "Old chore $5")
    await update_task(
        app, old, status="done", completed_by_user_id=leaver, completed_at=clock.now()
    )
    # Deleted and valueless chores don't count.
    gone = await _add(kid_c, "Gone $9")
    await kid_c.post(f"/api/v1/chores/{gone}/complete")
    await update_task(app, gone, deleted_at=clock.now())
    free = await _add(kid_c, "Free")
    await kid_c.post(f"/api/v1/chores/{free}/complete")

    tallies = (await kid_c.get("/api/v1/chores/allowance")).json()
    assert tallies == [
        {"userId": leaver, "name": "Leaver", "totalCents": 500, "last30Cents": 500},
        {"userId": kid, "name": "Kid", "totalCents": 425, "last30Cents": 125},
        {"userId": mom, "name": "Mom", "totalCents": 0, "last30Cents": 0},
        {"userId": teen, "name": "Teen", "totalCents": 0, "last30Cents": 0},
    ]
    spawned = await tasks_where(app, TaskRow.series_id == a)
    assert spawned == [], "one-off chores don't spawn"
    await kid_c.aclose()
