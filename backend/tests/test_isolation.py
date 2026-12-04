"""Tenant isolation: one household's rows never reach another household.

Run on their own by the "Tenant isolation" CI job (`pytest -m isolation`,
from Sane's tenant-isolation workflow), and by the full backend job too.

Stax's tenant scope is ``tenant_id`` (the household's Sane group, a foreign
key to ``sane.tenants``) + ``persona_id`` on every household table (Sane's
``TenantScopedMixin``), and every read of those tables goes through one
function, ``adapters/sql/base.py::scoped()``. The HTTP API takes the scope from
one place, ``api/deps.py::tenant_scope`` (the household's group and the
``default`` persona in a standalone run), so these probes put a second group's
rows in the same database and check that they are absent (404, never 403)
through the API, and through the SQL repository with two scopes side by side.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.adapters.sql.base import Base, TenantScopedMixin, scoped
from app.adapters.sql.tables import ListRow, ProjectRow, TaskRow
from app.adapters.sql.tasks import SqlTaskRepository
from app.domain.models import Scope
from app.domain.tasks import NewTask, TaskFilters

from .conftest import OTHER_TENANT, PERSONA, TENANT, tx

pytestmark = [pytest.mark.anyio, pytest.mark.isolation]

# Tables that hold no household data of their own: users and sign-in (Sane's
# `users` isn't tenant-scoped either), instance settings, and join tables that
# are only ever reached through a scoped parent. Every other table must carry
# tenant_id + persona_id. A new table goes in one group or the other.
UNSCOPED = {
    "users",
    "auth_sessions",
    "magic_link_tokens",
    "settings",
    "push_subs",
    "google_sync",
    "team_members",
    "project_members",
    "project_invites",
    "task_tags",
    "task_dependencies",
    "sync_map",
    "work_day_invites",
    "roadmap_votes",
    "ai_messages",
}


def test_every_household_table_carries_the_tenant_scope():
    scoped_tables = {
        m.class_.__tablename__
        for m in Base.registry.mappers
        if issubclass(m.class_, TenantScopedMixin)
    }
    for table in Base.metadata.sorted_tables:
        if table.name in UNSCOPED:
            assert table.name not in scoped_tables, f"{table.name} is scoped; drop it from UNSCOPED"
            continue
        assert table.name in scoped_tables, (
            f"{table.name} has no tenant scope: add TenantScopedMixin, or name it in "
            "UNSCOPED if it is only reached through a scoped parent"
        )
        cols = table.c
        assert not cols["tenant_id"].nullable and not cols["persona_id"].nullable


def test_scoped_filters_on_tenant_and_persona():
    scope = Scope(user_id="u", tenant_id="t-1", persona_id="p-1")
    where = str(scoped(select(TaskRow), TaskRow, scope).whereclause)
    assert "tasks.tenant_id" in where and "tasks.persona_id" in where


async def _other_household(app, owner_id: str) -> dict[str, str]:
    """A list, a task and a project in another tenant, in the same database."""
    other = {"tenant_id": OTHER_TENANT, "persona_id": PERSONA}
    async with tx(app) as s:
        lst = ListRow(name="Theirs", type="master", owner_user_id=owner_id, **other)
        project = ProjectRow(name="Their deck", owner_user_id=owner_id, **other)
        s.add_all([lst, project])
        await s.flush()
        task = TaskRow(list_id=lst.id, title="Their job", created_by=owner_id, **other)
        s.add(task)
        await s.flush()
        return {"list": lst.id, "task": task.id, "project": project.id}


async def test_api_never_shows_another_households_rows(app, household):
    # The same person id owns the other household's rows: the scope, not the
    # owner, is what keeps them out.
    admin = await household.person("Pat Parent", "admin")
    c = await household.client_for(admin)
    theirs = await _other_household(app, admin)

    assert (await c.get(f"/api/v1/tasks/{theirs['task']}")).status_code == 404
    assert (await c.get(f"/api/v1/projects/{theirs['project']}")).status_code == 404
    assert (await c.get(f"/api/v1/projects/{theirs['project']}/tasks")).status_code == 404

    assert theirs["task"] not in {t["id"] for t in (await c.get("/api/v1/tasks")).json()}
    assert theirs["project"] not in {p["id"] for p in (await c.get("/api/v1/projects")).json()}


async def test_api_cannot_change_another_households_rows(app, household):
    admin = await household.person("Pat Parent", "admin")
    c = await household.client_for(admin)
    theirs = await _other_household(app, admin)

    r = await c.patch(f"/api/v1/tasks/{theirs['task']}", json={"title": "Taken"})
    assert r.status_code == 404
    r = await c.post(f"/api/v1/tasks/{theirs['task']}/status", json={"status": "done"})
    assert r.status_code == 404
    r = await c.patch(f"/api/v1/projects/{theirs['project']}", json={"name": "Taken"})
    assert r.status_code == 404

    async with tx(app) as s:
        task = await s.get(TaskRow, theirs["task"])
        project = await s.get(ProjectRow, theirs["project"])
    assert (task.title, task.status, task.tenant_id) == ("Their job", "backlog", OTHER_TENANT)
    assert (project.name, project.tenant_id) == ("Their deck", OTHER_TENANT)


@pytest.mark.parametrize(
    ("tenant", "persona"),
    [
        pytest.param(OTHER_TENANT, PERSONA, id="other-tenant"),
        pytest.param(TENANT, "elsewhere", id="other-persona"),
    ],
)
async def test_repository_reads_and_writes_stay_in_scope(app, household, tenant, persona):
    owner = await household.person("Pat Parent", "admin")
    mine = household.scope(owner)
    other = Scope(user_id=owner, tenant_id=tenant, persona_id=persona)
    clock = app.state.container.clock
    async with tx(app) as s:
        repo = SqlTaskRepository(s, clock)
        list_id = await repo.ensure_master_list(mine, owner)
        tags = await repo.ensure_tags(mine, ["yard"])
        task_id = await repo.insert(mine, NewTask(list_id=list_id, title="Mow", created_by=owner))
        await repo.link_tags(task_id, list(tags.values()))

    async with tx(app) as s:
        repo = SqlTaskRepository(s, clock)
        assert (await repo.find(mine, task_id)) is not None
        assert await repo.find(other, task_id) is None
        assert await repo.list_master(other, list_id, TaskFilters(status="all")) == []
        assert await repo.views(other, [task_id]) == []
        assert await repo.all_tags(other) == []
        assert await repo.master_list_id(other, owner) is None
        await repo.update(other, task_id, {"title": "Taken"})

    async with tx(app) as s:
        row = await s.get(TaskRow, task_id)
    assert (row.title, row.tenant_id, row.persona_id) == ("Mow", TENANT, PERSONA)
