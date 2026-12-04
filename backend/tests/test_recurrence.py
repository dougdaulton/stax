"""Repeating tasks: what the next instance keeps, reopening, recolouring, and the crew path."""

from __future__ import annotations

import asyncio
from datetime import date, timedelta

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.adapters.sql.tables import ListRow, ProjectRow, TaskOccurrenceRow, TaskRow, UserRow

from .conftest import PERSONA, TENANT, migrate, tx
from .crew_helpers import clear_sent, make_team, sent, tasks_where

pytestmark = pytest.mark.anyio


@pytest.fixture
async def admin(household):
    uid = await household.person("Pat Parent", "admin")
    return uid, await household.client_for(uid)


def tick(app, minutes: int = 1) -> None:
    app.state.container.clock.at += timedelta(minutes=minutes)


async def create(c, **body) -> str:
    r = await c.post("/api/v1/tasks", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def status(c, task_id: str, to: str) -> None:
    r = await c.post(f"/api/v1/tasks/{task_id}/status", json={"status": to})
    assert r.status_code == 200, r.text


async def row(app, task_id: str) -> TaskRow:
    async with tx(app) as s:
        return await s.get(TaskRow, task_id)


async def series(app, series_id: str) -> list[TaskRow]:
    """The series' instances on the master list, oldest first."""
    rows = await tasks_where(app, TaskRow.series_id == series_id, TaskRow.deleted_at.is_(None))
    masters = [r for r in rows if r.source_task_id is None]
    return sorted(masters, key=lambda r: (r.created_at, r.id))


async def occurrences(app) -> list[TaskOccurrenceRow]:
    async with tx(app) as s:
        return list((await s.execute(select(TaskOccurrenceRow))).scalars())


async def test_next_instance_keeps_kind_colour_triage_and_project(app, admin):
    uid, a = admin
    async with tx(app) as s:
        project = ProjectRow(name="Spring", owner_user_id=uid, tenant_id=TENANT, persona_id=PERSONA)
        s.add(project)
        await s.flush()
        project_id = project.id
    task_id = await create(
        a,
        title="Clean gutters",
        kind="chore",
        color="teal",
        urgent=True,
        prioritizationModel="triage",
        delayConsequence="Water in the basement",
        recurrenceRule="monthly",
        dueDate="2026-07-10",
    )
    async with tx(app) as s:
        (await s.get(TaskRow, task_id)).project_id = project_id
    tick(app)
    await status(a, task_id, "done")
    _, nxt = await series(app, task_id)
    assert (nxt.kind, nxt.color, nxt.urgent) == ("chore", "teal", True)
    assert (nxt.prioritization_model, nxt.delay_consequence) == ("triage", "Water in the basement")
    assert nxt.project_id == project_id
    assert nxt.due_date == date(2026, 8, 10) and nxt.status == "backlog"


async def test_reopening_clears_the_finish_and_refinishing_respawns(app, admin):
    """The old bug: reopen kept completed_at, so finishing again never started the next one."""
    _, a = admin
    first = await create(a, title="Take out bins", recurrenceRule="weekly", dueDate="2026-07-15")
    tick(app)
    await status(a, first, "done")
    _, second = await series(app, first)

    # Finished by mistake: the admin deletes next week's and reopens this one.
    await a.delete(f"/api/v1/tasks/{second.id}")
    await status(a, first, "in_progress")
    reopened = await row(app, first)
    assert reopened.completed_at is None and reopened.completed_by_user_id is None
    tick(app)
    await status(a, first, "done")
    instances = await series(app, first)
    assert [t.id for t in instances][0] == first and len(instances) == 2
    assert instances[1].due_date == date(2026, 7, 22)
    # One record of the finish per task, not one per click.
    assert [o.task_id for o in await occurrences(app)] == [first]


async def test_refinishing_an_older_instance_never_doubles_the_series(app, admin):
    _, a = admin
    first = await create(a, title="Water lawn", recurrenceRule="daily", dueDate="2026-07-15")
    tick(app)
    await status(a, first, "done")
    tick(app)
    await status(a, first, "backlog")
    await status(a, first, "done")
    await status(a, first, "verified")
    assert len(await series(app, first)) == 2


async def test_verified_then_back_to_done_drops_only_the_verification(app, admin):
    _, a = admin
    task_id = await create(a, title="Sweep")
    await status(a, task_id, "verified")
    done_at = (await row(app, task_id)).completed_at
    await status(a, task_id, "done")
    t = await row(app, task_id)
    assert t.completed_at == done_at and t.verified_at is None


async def test_recolouring_leaves_the_next_instance_alone(app, admin):
    """The old bug: colour mirroring followed source_task_id onto next week's instance."""
    _, a = admin
    first = await create(a, title="Mow", recurrenceRule="weekly", color="green")
    tick(app)
    await status(a, first, "done")
    _, nxt = await series(app, first)
    await a.post(f"/api/v1/tasks/{first}/color", json={"color": "red"})
    assert (await row(app, first)).color == "red"
    assert (await row(app, nxt.id)).color == "green"


async def test_admin_finishing_an_assigned_series_hands_on_the_next(app, admin, household):
    _, a = admin
    kid = await household.person("Kit Kid", "member")
    first = await create(a, title="Feed fish", recurrenceRule="weekly", valueCents=200)
    r = await a.post("/api/v1/assignments", json={"taskId": first, "userId": kid})
    assert r.status_code == 200, r.text
    clear_sent(app)
    tick(app)
    await status(a, first, "done")
    _, nxt = await series(app, first)
    assert (nxt.status, nxt.assigned_to_user_id) == ("assigned", kid)
    [copy] = await tasks_where(app, TaskRow.source_task_id == nxt.id)
    assert (copy.assigned_to_user_id, copy.status, copy.value_cents) == (kid, "assigned", 200)
    assert [m["title"] for m in sent(app) if m["user_id"] == kid] == ["New job: Feed fish"]


async def test_a_team_series_goes_back_to_the_team(app, admin, household):
    _, a = admin
    teen = await household.person("Teen", "member")
    team = await make_team(app, "Yard crew", [teen])
    first = await create(a, title="Rake", recurrenceRule="weekly")
    await a.post("/api/v1/assignments", json={"taskId": first, "teamId": team})
    tick(app)
    await status(a, first, "done")
    _, nxt = await series(app, first)
    assert (nxt.assigned_team_id, nxt.assigned_to_user_id) == (team, None)


async def test_worker_finishing_a_recurring_job_starts_the_next(app, admin, household):
    """The old bug: the crew path set the master done without spawning, so it stopped."""
    _, a = admin
    kid = await household.person("Kit Kid", "member")
    first = await create(a, title="Walk dog", recurrenceRule="daily", dueDate="2026-07-15")
    r = await a.post("/api/v1/assignments", json={"taskId": first, "userId": kid})
    copy = r.json()["assignedTaskId"]
    k = await household.client_for(kid)
    tick(app)
    r = await k.post(f"/api/v1/jobs/{copy}/complete", json={"note": "done"})
    assert r.status_code == 200, r.text
    assert (await row(app, first)).status == "done"
    _, nxt = await series(app, first)
    assert (nxt.due_date, nxt.assigned_to_user_id) == (date(2026, 7, 16), kid)
    [occ] = await occurrences(app)
    assert (occ.task_id, occ.completed_by_user_id, occ.was_late) == (first, kid, False)
    # The admin verifying it afterwards doesn't start a third.
    await status(a, first, "verified")
    assert len(await series(app, first)) == 2
    await k.aclose()


async def test_deactivated_assignee_leaves_the_next_unassigned(app, admin, household):
    _, a = admin
    kid = await household.person("Kit Kid", "member")
    first = await create(a, title="Dishes", recurrenceRule="daily")
    await a.post("/api/v1/assignments", json={"taskId": first, "userId": kid})
    async with tx(app) as s:
        (await s.get(UserRow, kid)).deactivated_at = app.state.container.clock.now()
    tick(app)
    await status(a, first, "done")
    _, nxt = await series(app, first)
    assert (nxt.status, nxt.assigned_to_user_id) == ("backlog", None)


# ---------------------------------------------------------------- migration 0002


def test_migration_unlinks_old_spawns_but_keeps_copies(database_url, tmp_path):
    """Rows spawned before 0002 lose their source_task_id; assignment copies keep it."""
    url = database_url

    async def go() -> dict[str, str | None]:
        engine = create_async_engine(url)
        # Back to 0001 (no-op downgrade of 0002), load old-style rows, then upgrade again.
        async with engine.begin() as conn:
            await conn.execute(text("UPDATE alembic_version SET version_num = '0001'"))
        make = async_sessionmaker(engine)
        async with make() as s, s.begin():
            scope = {"tenant_id": TENANT, "persona_id": PERSONA}
            boss = UserRow(name="Boss", email="b@example.com", role="admin")
            kid = UserRow(name="Kid", email="k@example.com")
            s.add_all([boss, kid])
            await s.flush()
            master = ListRow(name="Master", type="master", owner_user_id=boss.id, **scope)
            mine = ListRow(name="My Jobs", type="personal", owner_user_id=kid.id, **scope)
            s.add_all([master, mine])
            await s.flush()

            def task(id_: str, list_id: str, **cols) -> TaskRow:
                return TaskRow(
                    id=id_,
                    list_id=list_id,
                    title=id_,
                    created_by=boss.id,
                    photo_urls=[],
                    **scope,
                    **cols,
                )

            s.add_all(
                [
                    task("a", master.id, recurrence_rule="weekly", series_id="a", status="done"),
                    task(
                        "b", master.id, recurrence_rule="weekly", series_id="a", source_task_id="a"
                    ),
                    task("old", master.id, recurrence_rule="daily", status="done"),
                    task("old-next", master.id, recurrence_rule="daily", source_task_id="old"),
                    task("copy", mine.id, source_task_id="b", assigned_to_user_id=kid.id),
                ]
            )
        await engine.dispose()

    asyncio.run(go())
    migrate(url)

    async def links() -> dict[str, str | None]:
        engine = create_async_engine(url)
        async with engine.connect() as conn:
            rows = (await conn.execute(text("SELECT id, source_task_id FROM tasks"))).all()
        await engine.dispose()
        return dict(rows)

    assert asyncio.run(links()) == {
        "a": None,
        "b": None,
        "old": None,
        "old-next": None,
        "copy": "b",
    }
