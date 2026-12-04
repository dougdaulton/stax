"""The demo household: seeds once, the demo admin and personas can sign in, data looks lived-in."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.adapters.sql.demo_seed import (
    DEMO_ADMIN_ID_KEY,
    DEMO_SEED_VERSION,
    DEMO_SEEDED_KEY,
    seed_demo,
)
from app.adapters.sql.tables import (
    ProjectRow,
    RoadmapVoteRow,
    SettingRow,
    TaskDependencyRow,
    TaskRow,
    UserRow,
)
from app.adapters.standalone.notify import LogNotifier
from app.api import create_app
from app.domain.clock import FixedClock

from .conftest import PERSONA, TENANT, client, make_settings, tx

pytestmark = pytest.mark.anyio


@pytest.fixture
async def demo_app(database_url):
    application = create_app(
        make_settings(database_url, demo=True), clock=FixedClock(), notifier=LogNotifier()
    )
    yield application
    await application.state.container.close()


async def _seed(app) -> bool:
    c = app.state.container
    async with tx(app) as s:
        return await seed_demo(s, tenant_id=TENANT, persona_id=PERSONA, clock=c.clock)


async def _count(s, model, *where) -> int:
    return (await s.execute(select(func.count()).select_from(model).where(*where))).scalar_one()


async def test_seeds_once(demo_app):
    assert await _seed(demo_app) is True
    async with tx(demo_app) as s:
        users = await _count(s, UserRow)
        tasks = await _count(s, TaskRow)
        assert users == 11
        assert (await s.get(SettingRow, DEMO_SEEDED_KEY)).value == DEMO_SEED_VERSION
        admin_id = (await s.get(SettingRow, DEMO_ADMIN_ID_KEY)).value
        admin = await s.get(UserRow, admin_id)
        assert (admin.name, admin.role) == ("Dana Rivera", "admin")
        # Every id fits the 36-character columns, every scoped row is in the household.
        assert await _count(s, TaskRow, TaskRow.tenant_id != TENANT) == 0
        assert await _count(s, TaskRow, func.length(TaskRow.id) > 36) == 0
    assert await _seed(demo_app) is False
    async with tx(demo_app) as s:
        assert await _count(s, UserRow) == users and await _count(s, TaskRow) == tasks


async def test_lived_in_data(demo_app):
    await _seed(demo_app)
    clock = demo_app.state.container.clock
    async with tx(demo_app) as s:
        projects = {p.name: p for p in (await s.execute(select(ProjectRow))).scalars()}
        assert {"Kitchen Refresh", "Backyard Overhaul"} <= set(projects)
        upcoming = [p for p in projects.values() if p.type == "workday" and p.status == "active"]
        assert [p.date for p in upcoming] == [clock.today() + timedelta(days=4)]
        assert await _count(s, TaskDependencyRow) == 3
        assert (
            await _count(s, TaskRow, TaskRow.status == "paid", TaskRow.source_task_id.is_not(None))
            == 11
        )  # noqa: E501
        assert await _count(s, RoadmapVoteRow) == 20
        # A worker copy points at its master, which mirrors its status.
        copy = (
            await s.execute(
                select(TaskRow).where(
                    TaskRow.title == "Mow the back lawn", TaskRow.source_task_id.is_not(None)
                )
            )  # noqa: E501
        ).scalar_one()
        master = await s.get(TaskRow, copy.source_task_id)
        assert copy.status == master.status == "in_progress"
        assert copy.due_date == clock.today()


async def test_demo_login_and_personas(demo_app):
    await _seed(demo_app)
    async with client(demo_app) as c:
        personas = (await c.get("/api/v1/auth/demo/personas")).json()
        names = {p["name"] for p in personas}
        assert len(personas) == 10 and "Dana Rivera" not in names
        assert {"Sam Rivera", "Cal Nguyen", "Luz Marín"} <= names

        r = await c.post("/api/v1/auth/demo", data={"username": "demo", "password": "demo"})
        assert r.status_code == 303 and r.headers["location"] == "/tasks"
        me = (await c.get("/api/v1/auth/me")).json()
        assert me["name"] == "Dana Rivera" and me["role"] == "admin" and me["family"] is True
        # The admin's projects and the work-day planner are populated.
        listed = (await c.get("/api/v1/projects")).json()
        assert len(listed) == 4
        # The garage day was 12 days ago, outside the planner's one-week window.
        assert len((await c.get("/api/v1/workdays")).json()) == 1

    luz = next(p for p in personas if p["name"] == "Luz Marín")
    async with client(demo_app) as c:
        r = await c.post("/api/v1/auth/demo", data={"userId": luz["id"]})
        assert r.status_code == 303 and r.headers["location"] == "/jobs"
        assert [p["name"] for p in (await c.get("/api/v1/projects")).json()] == ["Kitchen Refresh"]
