"""Tasks: who may change what, the Triage gate, recurrence, labels, import, and every read."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.adapters.sql.tables import (
    AuditLogRow,
    ListRow,
    ProjectInviteRow,
    ProjectRow,
    TagRow,
    TaskOccurrenceRow,
    TaskRow,
    TaskTagRow,
    TeamMemberRow,
    TeamRow,
)
from app.domain.rules import DELAY_CONSEQUENCE_ERROR
from app.domain.tasks import month_grid, parse_month, preview_import, strip_list_prefix

from .conftest import OTHER_TENANT, PERSONA, TENANT, tx

pytestmark = pytest.mark.anyio

# The fixture clock: Wednesday 2026-07-15, 17:00 UTC.
TODAY = date(2026, 7, 15)


@pytest.fixture
async def admin(household):
    uid = await household.person("Pat Parent", "admin")
    return uid, await household.client_for(uid)


@pytest.fixture
async def member(household):
    uid = await household.person("Kit Kid", "member")
    return uid, await household.client_for(uid)


def tick(app, minutes: int = 1) -> None:
    """Move the fixed clock so rows get distinct created_at (ordering is by it)."""
    app.state.container.clock.at += timedelta(minutes=minutes)


async def create(c, **body) -> str:
    r = await c.post("/api/v1/tasks", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def get(c, task_id: str) -> dict:
    r = await c.get(f"/api/v1/tasks/{task_id}")
    assert r.status_code == 200, r.text
    return r.json()


async def row(app, task_id: str) -> TaskRow:
    async with tx(app) as s:
        return await s.get(TaskRow, task_id)


async def audits(app, action: str) -> list[AuditLogRow]:
    async with tx(app) as s:
        return list(
            (await s.execute(select(AuditLogRow).where(AuditLogRow.action == action))).scalars()
        )


async def set_columns(app, task_id: str, **values) -> None:
    async with tx(app) as s:
        t = await s.get(TaskRow, task_id)
        for k, v in values.items():
            setattr(t, k, v)


# ---------------------------------------------------------------- pure helpers


def test_month_grid_is_sunday_first_whole_weeks():
    assert month_grid(date(2026, 7, 1)) == (date(2026, 6, 28), date(2026, 8, 1))
    # February 2026 starts on a Sunday and ends on a Saturday: no padding.
    assert month_grid(date(2026, 2, 1)) == (date(2026, 2, 1), date(2026, 2, 28))


def test_parse_month_falls_back_to_this_month():
    assert parse_month("2026-03", TODAY) == date(2026, 3, 1)
    assert parse_month("2026-13", TODAY) == date(2026, 7, 1)
    assert parse_month(None, TODAY) == date(2026, 7, 1)


def test_import_preview_strips_list_markers():
    assert strip_list_prefix("  - buy filters") == "buy filters"
    assert strip_list_prefix("1. clean gutters") == "clean gutters"
    assert strip_list_prefix("[x] take out trash") == "take out trash"
    rows = preview_import(
        "- mulch $30 @yard\n\n2) fix gate due:fri\n[ ] trash every:week\n#only", TODAY
    )
    assert [r.title for r in rows] == ["mulch", "fix gate", "trash"]
    assert rows[0].value_cents == 3000 and rows[0].category == "yard"
    assert rows[1].due_date == date(2026, 7, 17)
    assert rows[2].recurrence == "weekly"


# ---------------------------------------------------------------- permissions


async def test_only_admins_change_tasks(app, admin, member):
    _, a = admin
    _, m = member
    task_id = await create(a, title="Mow")
    for call in (
        m.post("/api/v1/tasks", json={"title": "x"}),
        m.post("/api/v1/tasks/quick-add", json={"text": "x"}),
        m.patch(f"/api/v1/tasks/{task_id}", json={"title": "y"}),
        m.delete(f"/api/v1/tasks/{task_id}"),
        m.post(f"/api/v1/tasks/{task_id}/status", json={"status": "done"}),
        m.post(f"/api/v1/tasks/{task_id}/color", json={"color": "red"}),
        m.post(f"/api/v1/tasks/{task_id}/quiet"),
        m.post("/api/v1/tasks/bulk-status", json={"ids": [task_id], "status": "done"}),
        m.post("/api/v1/tasks/import", json={"rows": []}),
        m.get("/api/v1/tasks"),
        m.get("/api/v1/patterns"),
    ):
        r = await call
        assert r.status_code == 403, r.text
        assert r.json()["error"] == "admin_required"
    assert (await row(app, task_id)).title == "Mow"


async def test_another_admin_cannot_see_or_touch_my_task(app, household, admin):
    _, a = admin
    other = await household.client_for(await household.person("Other Admin", "admin"))
    task_id = await create(a, title="Mine")
    assert (await other.get(f"/api/v1/tasks/{task_id}")).status_code == 404
    r = await other.patch(f"/api/v1/tasks/{task_id}", json={"title": "Theirs"})
    assert r.status_code == 404 and r.json()["message"] == "Task not found"
    assert (await other.get("/api/v1/tasks")).json() == []


async def test_member_reads_only_tasks_assigned_to_them(app, admin, member):
    _, a = admin
    kid, m = member
    mine = await create(a, title="Kid's job")
    other = await create(a, title="Not theirs")
    await set_columns(app, mine, assigned_to_user_id=kid, status="assigned")
    assert (await get(m, mine))["assigneeName"] == "Kit Kid"
    assert (await m.get(f"/api/v1/tasks/{other}")).status_code == 404


async def test_rows_from_another_household_are_absent(app, admin):
    uid, a = admin
    async with tx(app) as s:
        lst = ListRow(
            name="x", type="master", owner_user_id=uid, tenant_id=OTHER_TENANT, persona_id="p"
        )
        s.add(lst)
        await s.flush()
        t = TaskRow(
            list_id=lst.id,
            title="Elsewhere",
            created_by=uid,
            tenant_id=OTHER_TENANT,
            persona_id="p",
        )
        s.add(t)
        await s.flush()
        foreign = t.id
    assert (await a.get(f"/api/v1/tasks/{foreign}")).status_code == 404
    r = await a.post(f"/api/v1/tasks/{foreign}/status", json={"status": "done"})
    assert r.status_code == 404
    assert (await row(app, foreign)).status == "backlog"


# ---------------------------------------------------------------- create and validate


async def test_create_returns_the_server_computed_view(app, admin):
    _, a = admin
    task_id = await create(
        a,
        title="  Clean gutters ",
        priority="p1",
        valueCents=4000,
        dueDate="2026-07-14",
        tags=["Fall-Prep", "fall-prep ", "yard"],
        daysOfWeek=[1, 3],
        color="teal",
    )
    t = await get(a, task_id)
    assert t["title"] == "Clean gutters"
    assert [g["name"] for g in t["tags"]] == ["fall-prep", "yard"]
    assert t["urgency"] == {"tier": "late-1", "isQuietedToday": False, "daysLate": 1}
    assert t["quadrant"] == "do-now"  # important + late under Eisenhower
    assert t["score"] == 100 + 0 + 40  # p1, brand new, overdue
    assert t["listId"] and t["seriesId"] is None and t["kind"] == "work"
    assert t["daysOfWeek"] == [1, 3] and t["color"] == "teal"
    assert len(await audits(app, "task.created")) == 1


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ({"title": "   "}, "Title is required"),
        ({}, "Title is required"),
        ({"title": "x", "dueDate": "2026-02-31"}, "Date must be YYYY-MM-DD"),
        ({"title": "x", "dueDate": "7/4"}, "Date must be YYYY-MM-DD"),
        ({"title": "x", "priority": "p9"}, "Invalid priority"),
        ({"title": "x", "valueCents": -1}, "Value must be between $0 and $1,000,000"),
        ({"title": "x", "daysOfWeek": [7]}, "Days of the week must be 0 (Sunday) to 6 (Saturday)"),
        ({"title": "x", "tags": ["a"] * 26}, "A task can have at most 25 tags"),
        ({"title": "x" * 501}, "Title is too long (max 500 characters)"),
        (
            {"title": "x", "urgent": True, "prioritizationModel": "triage"},
            DELAY_CONSEQUENCE_ERROR,
        ),
        (
            {
                "title": "x",
                "urgent": True,
                "prioritizationModel": "triage",
                "delayConsequence": "   ",
            },
            DELAY_CONSEQUENCE_ERROR,
        ),
    ],
)
async def test_create_rejects_bad_input_with_the_forms_message(admin, body, message):
    _, a = admin
    r = await a.post("/api/v1/tasks", json=body)
    assert r.status_code == 422
    assert r.json()["message"] == message


async def test_recurring_task_is_its_own_series(admin):
    _, a = admin
    task_id = await create(
        a,
        title="Trash",
        recurrenceRule="weekly",
        urgent=True,
        prioritizationModel="triage",
        delayConsequence="  Bins overflow  ",
    )
    t = await get(a, task_id)
    assert t["seriesId"] == task_id
    assert t["delayConsequence"] == "Bins overflow"
    assert t["quadrant"] == "do-now"


async def test_quick_add_parses_tokens_against_the_household_day(app, admin):
    _, a = admin
    # 03:00 UTC on the 16th is still the 15th in Los Angeles.
    app.state.container.clock.at = datetime(2026, 7, 16, 3, 0, tzinfo=UTC)
    app.state.container.clock.timezone = "America/Los_Angeles"
    r = await a.post(
        "/api/v1/tasks/quick-add",
        json={"text": "Mow lawn @Yard !p1 $20.50 #weekend due:tomorrow every:week"},
    )
    assert r.status_code == 201
    t = await get(a, r.json()["id"])
    assert (t["title"], t["category"], t["priority"], t["valueCents"]) == (
        "Mow lawn",
        "yard",
        "p1",
        2050,
    )
    assert t["dueDate"] == "2026-07-16" and t["recurrenceRule"] == "weekly"
    assert [g["name"] for g in t["tags"]] == ["weekend"]
    [audit] = await audits(app, "task.created")
    assert audit.meta == {"via": "quickadd", "title": "Mow lawn"}

    r = await a.post("/api/v1/tasks/quick-add", json={"text": "!p1 #x"})
    assert r.status_code == 422 and r.json()["message"] == "Task needs a title"


# ---------------------------------------------------------------- update


async def test_update_changes_only_what_is_sent(app, admin):
    _, a = admin
    task_id = await create(a, title="Paint", notes="blue", category="house", tags=["a", "b"])
    r = await a.patch(f"/api/v1/tasks/{task_id}", json={"notes": None, "tags": ["b", "c"]})
    assert r.status_code == 200 and r.json() == {"ok": True}
    t = await get(a, task_id)
    assert t["title"] == "Paint" and t["notes"] is None and t["category"] == "house"
    assert [g["name"] for g in t["tags"]] == ["b", "c"]
    [audit] = await audits(app, "task.updated")
    assert audit.meta == {"changed": ["notes", "tags"]}
    # A null for a field that can't be cleared leaves it alone.
    await a.patch(f"/api/v1/tasks/{task_id}", json={"title": None, "priority": None})
    assert (await get(a, task_id))["title"] == "Paint"


async def test_triage_gate_checks_the_resulting_state(admin):
    _, a = admin
    task_id = await create(a, title="Fix roof", urgent=True)  # Eisenhower: no reason needed
    r = await a.patch(f"/api/v1/tasks/{task_id}", json={"prioritizationModel": "triage"})
    assert r.status_code == 422 and r.json()["message"] == DELAY_CONSEQUENCE_ERROR
    r = await a.patch(
        f"/api/v1/tasks/{task_id}",
        json={"prioritizationModel": "triage", "delayConsequence": "Leaks into the attic"},
    )
    assert r.status_code == 200
    # Clearing the reason while still urgent under Triage is refused...
    r = await a.patch(f"/api/v1/tasks/{task_id}", json={"delayConsequence": ""})
    assert r.status_code == 422
    # ...but dropping the urgent flag first is fine.
    assert (await a.patch(f"/api/v1/tasks/{task_id}", json={"urgent": False})).status_code == 200
    r = await a.patch(f"/api/v1/tasks/{task_id}", json={"delayConsequence": None})
    assert r.status_code == 200
    t = await get(a, task_id)
    assert t["prioritizationModel"] == "triage" and t["delayConsequence"] is None


async def test_becoming_recurring_backfills_the_series(app, admin):
    _, a = admin
    task_id = await create(a, title="Filters")
    await a.patch(f"/api/v1/tasks/{task_id}", json={"recurrenceRule": "monthly"})
    assert (await get(a, task_id))["seriesId"] == task_id
    audit = (await audits(app, "task.updated"))[-1]
    assert audit.meta == {"changed": ["recurrenceRule", "seriesId"]}


async def test_soft_delete_hides_the_task(app, admin):
    _, a = admin
    task_id = await create(a, title="Gone")
    assert (await a.delete(f"/api/v1/tasks/{task_id}")).status_code == 200
    assert (await a.get(f"/api/v1/tasks/{task_id}")).status_code == 404
    assert (await a.get("/api/v1/tasks?status=all")).json() == []
    assert (await row(app, task_id)).deleted_at is not None
    assert (await a.delete(f"/api/v1/tasks/{task_id}")).status_code == 404
    [audit] = await audits(app, "task.deleted")
    assert audit.meta == {"title": "Gone"}


# ---------------------------------------------------------------- status and recurrence


async def test_status_stamps_completed_and_verified_once(app, admin):
    _, a = admin
    task_id = await create(a, title="Sweep")
    await a.post(f"/api/v1/tasks/{task_id}/status", json={"status": "done"})
    first = (await row(app, task_id)).completed_at
    assert first is not None and (await row(app, task_id)).verified_at is None
    tick(app, 60)
    await a.post(f"/api/v1/tasks/{task_id}/status", json={"status": "verified"})
    t = await row(app, task_id)
    assert t.completed_at == first and t.verified_at is not None
    r = await a.post(f"/api/v1/tasks/{task_id}/status", json={"status": "finished"})
    assert r.status_code == 422 and r.json()["message"] == "Invalid status"
    audit = (await audits(app, "task.status_changed"))[-1]
    assert audit.meta == {"from": "done", "to": "verified"}


async def test_completing_a_recurring_task_spawns_the_next(app, admin):
    uid, a = admin
    task_id = await create(
        a,
        title="Water plants",
        notes="the ferns",
        category="garden",
        priority="p1",
        valueCents=300,
        recurrenceRule="weekly",
        dueDate="2026-07-13",
        daysOfWeek=[1],
        photoRequired=True,
        tags=["green"],
    )
    tick(app)
    await a.post(f"/api/v1/tasks/{task_id}/status", json={"status": "done"})
    open_tasks = (await a.get("/api/v1/tasks")).json()
    [spawn] = [t for t in open_tasks if t["id"] != task_id]
    assert spawn["dueDate"] == "2026-07-20"  # anchored on the old due date, not today
    assert spawn["status"] == "backlog"
    # Linked by the series; source_task_id is only for a worker's copy.
    assert spawn["sourceTaskId"] is None and spawn["seriesId"] == task_id
    for key in ("title", "notes", "category", "priority", "valueCents", "daysOfWeek"):
        assert spawn[key] == (await get(a, task_id))[key]
    assert spawn["photoRequired"] is True
    assert [g["name"] for g in spawn["tags"]] == ["green"]

    async with tx(app) as s:
        [occ] = (await s.execute(select(TaskOccurrenceRow))).scalars().all()
    assert (occ.series_id, occ.task_id, occ.due_date) == (task_id, task_id, date(2026, 7, 13))
    assert occ.was_late is True and occ.completed_by_user_id == uid
    created = await audits(app, "task.created")
    assert created[-1].meta == {"via": "recurrence", "sourceTaskId": task_id}
    status = (await audits(app, "task.status_changed"))[-1]
    assert status.meta["spawnedTaskId"] == spawn["id"]

    # Reopening and finishing again doesn't spawn a second copy.
    await a.post(f"/api/v1/tasks/{task_id}/status", json={"status": "backlog"})
    await a.post(f"/api/v1/tasks/{task_id}/status", json={"status": "done"})
    assert len((await a.get("/api/v1/tasks?status=all")).json()) == 2


async def test_lateness_uses_the_household_day(app, admin):
    _, a = admin
    app.state.container.clock.timezone = "America/Los_Angeles"
    app.state.container.clock.at = datetime(2026, 7, 15, 12, 0, tzinfo=UTC)
    task_id = await create(a, title="Feed cat", recurrenceRule="daily", dueDate="2026-07-15")
    # 06:30 UTC on the 16th is 23:30 on the 15th in LA: still on time.
    app.state.container.clock.at = datetime(2026, 7, 16, 6, 30, tzinfo=UTC)
    await a.post(f"/api/v1/tasks/{task_id}/status", json={"status": "done"})
    async with tx(app) as s:
        [occ] = (await s.execute(select(TaskOccurrenceRow))).scalars().all()
    assert occ.was_late is False


async def test_old_series_without_an_id_gets_one_on_completion(app, admin):
    _, a = admin
    task_id = await create(a, title="Legacy", recurrenceRule="daily")
    await set_columns(app, task_id, series_id=None)
    await a.post(f"/api/v1/tasks/{task_id}/status", json={"status": "done"})
    assert (await row(app, task_id)).series_id == task_id
    async with tx(app) as s:
        # No due date: nothing to measure lateness against, so no occurrence.
        assert (await s.execute(select(TaskOccurrenceRow))).first() is None


async def test_bulk_status(app, admin):
    _, a = admin
    one, two = await create(a, title="One"), await create(a, title="Two")
    r = await a.post(
        "/api/v1/tasks/bulk-status", json={"ids": [one, two, one, "nope"], "status": "done"}
    )
    assert r.json() == {"updated": 2, "failed": 1}
    assert (await row(app, one)).status == "done"
    for body, message in (
        ({"ids": [], "status": "done"}, "Nothing selected"),
        ({"ids": ["x"] * 501, "status": "done"}, "Too many at once (max 500)"),
        ({"ids": [one], "status": "bogus"}, "Invalid status"),
    ):
        r = await a.post("/api/v1/tasks/bulk-status", json=body)
        assert r.status_code == 422 and r.json()["message"] == message


# ---------------------------------------------------------------- labels


async def test_color_mirrors_onto_live_copies(app, admin):
    uid, a = admin
    master = await create(a, title="Paint fence")
    async with tx(app) as s:
        lst = (await s.get(TaskRow, master)).list_id
        copies = []
        for deleted in (None, datetime(2026, 7, 1, tzinfo=UTC)):
            c = TaskRow(
                list_id=lst,
                title="copy",
                created_by=uid,
                source_task_id=master,
                deleted_at=deleted,
                tenant_id=TENANT,
                persona_id=PERSONA,
            )
            s.add(c)
            await s.flush()
            copies.append(c.id)
    assert (await a.post(f"/api/v1/tasks/{master}/color", json={"color": "red"})).status_code == 200
    assert (await row(app, master)).color == "red"
    assert (await row(app, copies[0])).color == "red"
    assert (await row(app, copies[1])).color is None
    await a.post(f"/api/v1/tasks/{master}/color", json={"color": None})
    assert (await row(app, copies[0])).color is None
    r = await a.post(f"/api/v1/tasks/{master}/color", json={"color": "chartreuse"})
    assert r.status_code == 422 and r.json()["message"] == "Invalid color"


async def test_quiet_for_today_only(app, admin):
    _, a = admin
    task_id = await create(a, title="Late thing", dueDate="2026-07-10")
    await a.post(f"/api/v1/tasks/{task_id}/quiet")
    t = await get(a, task_id)
    assert t["quietedOn"] == "2026-07-15"
    assert t["urgency"] == {"tier": "late-3", "isQuietedToday": True, "daysLate": 5}
    tick(app, 24 * 60)
    assert (await get(a, task_id))["urgency"]["isQuietedToday"] is False


# ---------------------------------------------------------------- reads


async def test_master_list_filters_and_sorts(app, admin):
    _, a = admin
    low = await create(a, title="Low", priority="p3", category="yard", tags=["weekend"])
    tick(app)
    dated = await create(a, title="Dated", priority="p2", dueDate="2026-07-20", valueCents=500)
    tick(app)
    big = await create(a, title="Big job", priority="p1", notes="LADDER needed", valueCents=9000)
    tick(app)
    done = await create(a, title="Finished")
    await a.post(f"/api/v1/tasks/{done}/status", json={"status": "done"})

    async def ids(query: str = "") -> list[str]:
        return [t["id"] for t in (await a.get(f"/api/v1/tasks{query}")).json()]

    assert await ids() == [big, dated, low]  # score: p1 > p2 (+due soon) > p3
    assert await ids("?sort=created") == [big, dated, low]
    assert await ids("?sort=due") == [dated, big, low]  # undated last, newest first
    assert await ids("?sort=value") == [big, dated, low]
    assert await ids("?status=done") == [done]
    assert len(await ids("?status=all")) == 4
    assert await ids("?status=nonsense") == [big, dated, low]  # falls back to open
    assert await ids("?priority=p3") == [low]
    assert await ids("?category=yard") == [low]
    assert await ids("?tag=weekend") == [low]
    assert await ids("?tag=missing") == []
    assert await ids("?q=ladder") == [big]  # notes, any case
    assert await ids("?q=big") == [big]
    await set_columns(app, dated, assigned_to_user_id=None, status="assigned")
    assert set(await ids("?needs=1")) == {big, low}


async def test_categories_unfiled_and_tags(app, admin):
    uid, a = admin
    one = await create(a, title="A", category="yard", tags=["z", "m"])
    await create(a, title="B", category="house")
    await create(a, title="C", category="")
    filed = await create(a, title="D", category="yard")
    async with tx(app) as s:
        p = ProjectRow(name="Deck", owner_user_id=uid, tenant_id=TENANT, persona_id=PERSONA)
        s.add(p)
        await s.flush()
        (await s.get(TaskRow, filed)).project_id = p.id
    assert (await a.get("/api/v1/tasks/categories")).json() == ["house", "yard"]
    unfiled = (await a.get("/api/v1/tasks/unfiled")).json()
    assert filed not in {u["id"] for u in unfiled} and one in {u["id"] for u in unfiled}
    assert set(unfiled[0]) == {"id", "title", "status"}
    assert [t["name"] for t in (await a.get("/api/v1/tags")).json()] == ["m", "z"]


async def test_members_get_empty_admin_lists(member):
    _, m = member
    assert (await m.get("/api/v1/tasks/categories")).json() == []
    assert (await m.get("/api/v1/tasks/unfiled")).json() == []


async def test_matrix_groups_each_persons_open_tasks(app, household, admin, member):
    _, a = admin
    kid, m = member
    do_now = await create(a, title="Due today", priority="p1", dueDate="2026-07-15")
    schedule = await create(a, title="Later", priority="p2", dueDate="2026-08-01")
    delegate = await create(a, title="Flagged", priority="p3", urgent=True)
    drop = await create(a, title="Someday", priority="p3")
    triage_late = await create(
        a, title="Undated", priority="p1", prioritizationModel="triage", dueDate="2026-07-01"
    )
    closed = await create(a, title="Done", priority="p1", urgent=True)
    await a.post(f"/api/v1/tasks/{closed}/status", json={"status": "done"})

    body = (await a.get("/api/v1/matrix")).json()
    assert body["model"] == "eisenhower"
    grid = {q["quadrant"]: [t["id"] for t in q["tasks"]] for q in body["quadrants"]}
    assert grid == {
        "do-now": [do_now],
        "schedule": [schedule],
        "delegate": [delegate],
        "drop": [drop],
    }
    triage = (await a.get("/api/v1/matrix?model=triage")).json()
    # Under Triage only the urgent flag counts, so a late task is still "schedule".
    assert {q["quadrant"]: [t["id"] for t in q["tasks"]] for q in triage["quadrants"]} == {
        "do-now": [],
        "schedule": [triage_late],
        "delegate": [],
        "drop": [],
    }

    # A member sees what is assigned to them or their team, not the master list.
    async with tx(app) as s:
        team = TeamRow(name="Crew", tenant_id=TENANT, persona_id=PERSONA)
        s.add(team)
        await s.flush()
        s.add(TeamMemberRow(team_id=team.id, user_id=kid))
        (await s.get(TaskRow, drop)).assigned_team_id = team.id
        (await s.get(TaskRow, schedule)).assigned_to_user_id = kid
    mine = {t["id"] for t in (await m.get("/api/v1/tasks/prioritization")).json()}
    assert mine == {drop, schedule}
    mgrid = {
        q["quadrant"]: len(q["tasks"]) for q in (await m.get("/api/v1/matrix")).json()["quadrants"]
    }
    assert mgrid == {"do-now": 0, "schedule": 1, "delegate": 0, "drop": 1}


async def test_patterns_show_recent_history_per_series(app, household, admin, member):
    uid, a = admin
    kid, m = member
    assert (await a.get("/api/v1/patterns")).json() == []
    # Twelve finished weeks: the strip keeps the last ten, oldest first.
    app.state.container.clock.at = datetime(2026, 4, 14, tzinfo=UTC)
    task_id = await create(a, title="Walk dog", recurrenceRule="weekly", dueDate="2026-04-15")
    for week in range(12):
        app.state.container.clock.at = datetime(2026, 4, 15, 18, tzinfo=UTC) + timedelta(
            weeks=week, days=1 if week % 3 == 0 else 0
        )
        await a.post(f"/api/v1/tasks/{task_id}/status", json={"status": "done"})
        tasks = (await a.get("/api/v1/tasks")).json()
        task_id = next(t["id"] for t in tasks if t["title"] == "Walk dog")
    await set_columns(app, task_id, assigned_to_user_id=kid)
    # A series with one occurrence isn't shown yet.
    once = await create(a, title="Aardvark", recurrenceRule="daily", dueDate="2026-07-14")
    await a.post(f"/api/v1/tasks/{once}/status", json={"status": "done"})

    [series] = (await a.get("/api/v1/patterns")).json()
    assert series["title"] == "Walk dog" and series["assigneeName"] == "Kit Kid"
    assert series["total"] == 10 and len(series["occurrences"]) == 10
    dues = [o["dueDate"] for o in series["occurrences"]]
    assert dues == sorted(dues) and dues[0] == "2026-04-29"
    lates = [o["wasLate"] for o in series["occurrences"]]
    assert series["onTimeCount"] == lates.count(False) == 7
    assert (await m.get("/api/v1/patterns")).status_code == 403


async def test_calendar_by_role(app, household, admin, member):
    uid, a = admin
    kid, m = member
    in_month = await create(a, title="Gutters", dueDate="2026-07-20", valueCents=4000)
    edge = await create(a, title="Edge", dueDate="2026-06-29")  # leading grid day
    await create(a, title="August", dueDate="2026-08-10")
    await create(a, title="Undated")
    async with tx(app) as s:
        wd = ProjectRow(
            name="Deck day",
            type="workday",
            owner_user_id=uid,
            date=date(2026, 7, 18),
            tenant_id=TENANT,
            persona_id=PERSONA,
        )
        gone = ProjectRow(
            name="Archived day",
            type="workday",
            status="archived",
            owner_user_id=uid,
            date=date(2026, 7, 19),
            tenant_id=TENANT,
            persona_id=PERSONA,
        )
        s.add_all([wd, gone])
        await s.flush()
        s.add(ProjectInviteRow(project_id=wd.id, user_id=kid))
        (await s.get(TaskRow, in_month)).assigned_to_user_id = kid

    body = (await a.get("/api/v1/calendar")).json()
    assert (body["month"], body["start"], body["end"]) == ("2026-07", "2026-06-28", "2026-08-01")
    events = {(e["type"], e["title"]): e for e in body["events"]}
    assert set(events) == {("task", "Gutters"), ("task", "Edge"), ("workday", "Deck day")}
    assert events[("task", "Gutters")]["href"] == f"/tasks/{in_month}"
    assert events[("task", "Gutters")]["valueCents"] == 4000
    assert events[("workday", "Deck day")]["href"] == f"/projects/{wd.id}"
    assert edge in {e["id"] for e in body["events"]}

    aug = (await a.get("/api/v1/calendar?m=2026-08")).json()
    assert aug["month"] == "2026-08" and [e["title"] for e in aug["events"]] == ["August"]

    mine = (await m.get("/api/v1/calendar")).json()["events"]
    assert {(e["type"], e["title"], e["href"]) for e in mine} == {
        ("task", "Gutters", f"/jobs/{in_month}"),
        ("workday", "Deck day", f"/projects/{wd.id}"),
    }
    r = await a.get("/api/v1/calendar/events", params={"from": "2026-07-20", "to": "2026-07-20"})
    assert [e["title"] for e in r.json()] == ["Gutters"]
    r = await a.get("/api/v1/calendar/events", params={"from": "2026-07-20", "to": "2026-07-01"})
    assert r.status_code == 422


# ---------------------------------------------------------------- import and lists


async def test_import_puts_chores_on_the_family_list(app, admin):
    uid, a = admin
    rows = [
        {
            "title": " Fix gate ",
            "category": None,
            "priority": "p1",
            "valueCents": 2500,
            "tags": ["Repairs"],
            "dueDate": "2026-07-18",
            "recurrence": None,
            "kind": "work",
        },
        {
            "title": "Dishes",
            "category": "kitchen",
            "priority": "p2",
            "valueCents": None,
            "tags": ["repairs", "daily"],
            "dueDate": None,
            "recurrence": "daily",
            "kind": "chore",
        },
    ]
    r = await a.post("/api/v1/tasks/import", json={"rows": rows})
    assert r.status_code == 201 and r.json() == {"created": 2}
    async with tx(app) as s:
        tasks = {t.title: t for t in (await s.execute(select(TaskRow))).scalars()}
        lists = {lst.id: lst for lst in (await s.execute(select(ListRow))).scalars()}
        family = (await s.execute(select(TeamRow).where(TeamRow.is_family.is_(True)))).scalar()
        tag_names = {t.name for t in (await s.execute(select(TagRow))).scalars()}
        links = (await s.execute(select(TaskTagRow))).all()
    assert lists[tasks["Fix gate"].list_id].type == "master"
    chore_list = lists[tasks["Dishes"].list_id]
    assert chore_list.type == "team" and chore_list.team_id == family.id
    assert tasks["Dishes"].kind == "chore" and tasks["Dishes"].recurrence_rule == "daily"
    assert tag_names == {"repairs", "daily"} and len(links) == 3
    [audit] = await audits(app, "tasks.imported")
    assert audit.meta == {"count": 2} and audit.entity_id is None

    for body, message in (
        ({"rows": []}, "Nothing to import"),
        ({"rows": [rows[0]] * 101}, "Imports are capped at 100 tasks at a time"),
        ({"rows": [{**rows[0], "title": "  "}]}, "Every row needs a title"),
        ({"rows": [{**rows[0], "kind": "nap"}]}, "Invalid kind"),
    ):
        r = await a.post("/api/v1/tasks/import", json=body)
        assert r.status_code == 422 and r.json()["message"] == message


async def test_import_preview(admin, member):
    _, a = admin
    _, m = member
    r = await a.post(
        "/api/v1/tasks/import/preview", json={"text": "- mulch beds $30 @yard\n1. gutters due:sat"}
    )
    assert r.json() == [
        {
            "title": "mulch beds",
            "category": "yard",
            "priority": "p2",
            "valueCents": 3000,
            "tags": [],
            "dueDate": None,
            "recurrence": None,
        },
        {
            "title": "gutters",
            "category": None,
            "priority": "p2",
            "valueCents": None,
            "tags": [],
            "dueDate": "2026-07-18",
            "recurrence": None,
        },
    ]
    assert (await m.post("/api/v1/tasks/import/preview", json={"text": "x"})).status_code == 403


async def test_ensure_lists(app, household, admin, member):
    uid, a = admin
    kid, m = member
    master = (await a.post("/api/v1/lists/master")).json()["id"]
    assert (await a.post("/api/v1/lists/master")).json()["id"] == master
    assert (await m.post("/api/v1/lists/master")).status_code == 403
    theirs = (await a.post("/api/v1/lists/personal", json={"userId": kid, "name": "Kit's"})).json()
    mine = (await m.post("/api/v1/lists/personal", json={})).json()
    assert theirs == mine
    async with tx(app) as s:
        assert (await s.get(ListRow, mine["id"])).name == "Kit's"
    r = await m.post("/api/v1/lists/personal", json={"userId": uid})
    assert r.status_code == 403
