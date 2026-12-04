"""Projects: owner vs member views, members and teams, task filing, dependencies
(same project, no loops), member copies on the board, the printable checklist."""

from __future__ import annotations

from datetime import date, time

import pytest
from sqlalchemy import select

from app.adapters.sql.common import ensure_master_list, ensure_personal_list
from app.adapters.sql.tables import (
    AuditLogRow,
    ProjectRow,
    TaskDependencyRow,
    TaskRow,
    TeamMemberRow,
    TeamRow,
)
from app.domain.projects import DepEdge, would_create_cycle

from .conftest import PERSONA, TENANT, tx

pytestmark = pytest.mark.anyio

SCOPE = {"tenant_id": TENANT, "persona_id": PERSONA}


async def add_task(app, household, list_owner: str, title: str, **fields) -> str:
    """A task row straight in the database (the tasks domain owns creating them)."""
    async with tx(app) as s:
        scope = household.scope(list_owner)
        if fields.pop("personal", False):
            list_id = await ensure_personal_list(s, scope, list_owner)
        else:
            list_id = await ensure_master_list(s, scope, list_owner)
        row = TaskRow(list_id=list_id, title=title, created_by=list_owner, **SCOPE, **fields)
        s.add(row)
        await s.flush()
        return row.id


async def add_team(app, name: str, members: list[str]) -> str:
    async with tx(app) as s:
        team = TeamRow(name=name, **SCOPE)
        s.add(team)
        await s.flush()
        for m in members:
            s.add(TeamMemberRow(team_id=team.id, user_id=m))
        return team.id


async def new_project(c, name: str = "Kitchen Refresh", type: str = "project") -> str:
    r = await c.post("/api/v1/projects", json={"name": name, "type": type})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_cycle_check():
    edges = [DepEdge("b", "a"), DepEdge("c", "b")]  # b waits for a, c waits for b
    assert would_create_cycle(edges, "a", "a")
    assert would_create_cycle(edges, "a", "c")  # a -> c -> b -> a
    assert would_create_cycle(edges, "a", "b")
    assert not would_create_cycle(edges, "c", "a")
    assert not would_create_cycle(edges, "d", "c")


async def test_create_validation_and_owner_list(app, household):
    admin = await household.person("Dana", "admin")
    member = await household.person("Max", "member")
    async with await household.client_for(admin) as c:
        r = await c.post("/api/v1/projects", json={"name": "   "})
        assert r.status_code == 422 and r.json()["message"] == "Name is required"
        r = await c.post("/api/v1/projects", json={"name": "x" * 121})
        assert r.json()["message"] == "Name is too long"
        r = await c.post("/api/v1/projects", json={"name": "A", "type": "other"})
        assert r.json()["message"] == "Invalid project type"

        pid = await new_project(c, "  Kitchen Refresh  ")
        await new_project(c, "Saturday", "workday")
        projects = (await c.get("/api/v1/projects")).json()
        assert {p["name"] for p in projects} == {"Kitchen Refresh", "Saturday"}
        first = next(p for p in projects if p["id"] == pid)
        assert first["status"] == "active" and first["type"] == "project"
        assert first["taskCount"] == 0 and first["createdAt"].endswith("+00:00")

        assert (await c.patch(f"/api/v1/projects/{pid}", json={"name": " Kitchen "})).json() == {
            "ok": True
        }
        r = await c.patch(f"/api/v1/projects/{pid}", json={"status": "bogus"})
        assert r.json()["message"] == "Invalid status"
        await c.patch(f"/api/v1/projects/{pid}", json={"status": "done", "notes": "  hi  "})
        board = (await c.get(f"/api/v1/projects/{pid}/board")).json()
        assert board["project"]["name"] == "Kitchen"
        assert board["project"]["status"] == "done" and board["project"]["notes"] == "hi"
        await c.patch(f"/api/v1/projects/{pid}", json={"notes": "   "})
        assert (await c.get(f"/api/v1/projects/{pid}")).json()["notes"] is None

    async with await household.client_for(member) as c:
        r = await c.post("/api/v1/projects", json={"name": "Mine"})
        assert r.status_code == 403
        assert (await c.patch(f"/api/v1/projects/{pid}", json={"name": "X"})).status_code == 403
        assert (await c.get("/api/v1/projects")).json() == []

    async with tx(app) as s:
        actions = [
            a.action
            for a in (
                await s.execute(select(AuditLogRow).order_by(AuditLogRow.created_at))
            ).scalars()
        ]
        assert actions.count("project.created") == 2
        assert "project.renamed" in actions and "project.status_changed" in actions


async def test_permissions_owner_member_other_admin_stranger(app, household):
    owner = await household.person("Dana", "admin")
    other_admin = await household.person("Olive", "admin")
    luz = await household.person("Luz", "member")
    cal = await household.person("Cal", "captain")
    stranger = await household.person("Stan", "member")
    crew = await add_team(app, "Inside Crew", [cal])

    async with await household.client_for(owner) as c:
        pid = await new_project(c)
        archived = await new_project(c, "Old")
        await c.patch(f"/api/v1/projects/{archived}", json={"status": "archived"})
        assert (
            await c.post(f"/api/v1/projects/{pid}/members", json={"userId": luz})
        ).status_code == 200
        r = await c.post(f"/api/v1/projects/{pid}/members", json={"teamId": crew})
        assert r.status_code == 200
        # Adding again is a no-op.
        await c.post(f"/api/v1/projects/{pid}/members", json={"userId": luz})
        await c.post(f"/api/v1/projects/{archived}/members", json={"userId": luz})
        r = await c.post(f"/api/v1/projects/{pid}/members", json={})
        assert r.json()["message"] == "Missing member"
        r = await c.post(f"/api/v1/projects/{pid}/members", json={"teamId": "nope"})
        assert r.status_code == 404

        board = (await c.get(f"/api/v1/projects/{pid}/board")).json()
        assert board["isOwner"] is True
        members = board["members"]
        # (Same clock tick in tests, so compare without order.)
        assert sorted((m["kind"], m["name"]) for m in members) == [
            ("team", "Inside Crew"),
            ("user", "Luz"),
        ]

    # A member sees it read-only (direct or through a team), not archived ones.
    for viewer in (luz, cal):
        async with await household.client_for(viewer) as c:
            listed = (await c.get("/api/v1/projects")).json()
            assert [p["id"] for p in listed] == [pid]
            board = (await c.get(f"/api/v1/projects/{pid}/board")).json()
            assert board["isOwner"] is False and board["members"] == []
            assert board["candidates"] == []
            r = await c.patch(f"/api/v1/projects/{pid}", json={"name": "Hijack"})
            assert r.status_code == 403

    # Another admin isn't the owner: as before, the project isn't there for them.
    async with await household.client_for(other_admin) as c:
        assert (await c.get("/api/v1/projects")).json() == []
        assert (await c.get(f"/api/v1/projects/{pid}/board")).status_code == 404
        r = await c.patch(f"/api/v1/projects/{pid}", json={"name": "Mine now"})
        assert r.status_code == 404 and r.json()["message"] == "Project not found"

    async with await household.client_for(stranger) as c:
        assert (await c.get(f"/api/v1/projects/{pid}/board")).status_code == 404

    # Removing the membership takes the visibility away.
    async with await household.client_for(owner) as c:
        row_id = next(m["id"] for m in members if m["kind"] == "user")
        assert (await c.delete(f"/api/v1/projects/{pid}/members/{row_id}")).status_code == 200
    async with await household.client_for(luz) as c:
        assert (await c.get(f"/api/v1/projects/{pid}/board")).status_code == 404


async def test_tasks_dependencies_and_member_copies(app, household):
    owner = await household.person("Dana", "admin")
    luz = await household.person("Luz", "member")
    theo = await household.person("Theo", "member")
    prep = await add_task(app, household, owner, "Empty cabinets", value_cents=2500)
    paint = await add_task(app, household, owner, "Paint cabinets")
    hardware = await add_task(app, household, owner, "Install hardware")
    loose = await add_task(app, household, owner, "Unfiled job")
    # Luz's worker copy of "Paint cabinets"; Theo's copy of it shouldn't show for Luz.
    luz_copy = await add_task(
        app, household, luz, "Paint cabinets", personal=True,
        source_task_id=paint, assigned_to_user_id=luz, status="assigned",
    )  # fmt: skip
    await add_task(
        app, household, theo, "Paint cabinets", personal=True,
        source_task_id=paint, assigned_to_user_id=theo, status="in_progress",
    )  # fmt: skip

    async with await household.client_for(owner) as c:
        pid = await new_project(c)
        other = await new_project(c, "Backyard")
        for t in (prep, paint, hardware):
            assert (await c.post(f"/api/v1/projects/{pid}/tasks", json={"taskId": t})).json() == {
                "ok": True
            }
        r = await c.post(f"/api/v1/projects/{pid}/tasks", json={"taskId": "missing"})
        assert r.status_code == 404

        board = (await c.get(f"/api/v1/projects/{pid}/board")).json()
        assert {t["id"] for t in board["tasks"]} == {prep, paint, hardware}
        task = next(t for t in board["tasks"] if t["id"] == prep)
        assert task["valueCents"] == 2500 and "score" in task and "quadrant" in task
        # Candidates: master-list tasks in no project (worker copies live elsewhere).
        assert [x["id"] for x in board["candidates"]] == [loose]
        counts = {p["id"]: p["taskCount"] for p in (await c.get("/api/v1/projects")).json()}
        assert counts == {pid: 3, other: 0}

        dep = f"/api/v1/projects/{pid}/dependencies"
        assert (
            await c.post(dep, json={"taskId": paint, "dependsOnTaskId": prep})
        ).status_code == 200
        r = await c.post(dep, json={"taskId": hardware, "dependsOnTaskId": paint})
        assert r.status_code == 200
        # Idempotent.
        await c.post(dep, json={"taskId": hardware, "dependsOnTaskId": paint})

        r = await c.post(dep, json={"taskId": paint, "dependsOnTaskId": paint})
        assert r.status_code == 422 and r.json()["message"] == "A task can't depend on itself"
        r = await c.post(dep, json={"taskId": prep, "dependsOnTaskId": hardware})
        assert r.status_code == 409 and r.json()["message"] == "That would create a dependency loop"
        r = await c.post(dep, json={"taskId": prep, "dependsOnTaskId": loose})
        assert r.json()["message"] == "Both tasks must be in this project"
        r = await c.post(
            f"/api/v1/projects/{other}/dependencies",
            json={"taskId": prep, "dependsOnTaskId": paint},
        )  # noqa: E501
        assert r.json()["message"] == "Both tasks must be in this project"
        r = await c.post(dep, json={"taskId": "", "dependsOnTaskId": prep})
        assert r.json()["message"] == "Missing task"

        edges = (await c.get(f"/api/v1/projects/{pid}/board")).json()["dependencies"]
        assert {(e["taskId"], e["dependsOnTaskId"]) for e in edges} == {
            (paint, prep),
            (hardware, paint),
        }
        r = await c.delete(f"{dep}/{hardware}/{paint}")
        assert r.status_code == 200
        assert len((await c.get(f"/api/v1/projects/{pid}/board")).json()["dependencies"]) == 1

        await c.post(f"/api/v1/projects/{pid}/members", json={"userId": luz})

    async with await household.client_for(luz) as c:
        board = (await c.get(f"/api/v1/projects/{pid}/board")).json()
        assert board["myCopies"] == {paint: {"id": luz_copy, "status": "assigned"}}
        assert board["dependencies"] == [{"taskId": paint, "dependsOnTaskId": prep}]
        # Only the owner edits.
        r = await c.post(
            f"/api/v1/projects/{pid}/dependencies",
            json={"taskId": hardware, "dependsOnTaskId": prep},
        )  # noqa: E501
        assert r.status_code == 403

    async with await household.client_for(owner) as c:
        # Taking a task out leaves the task itself; its edges stop showing.
        assert (await c.delete(f"/api/v1/projects/{pid}/tasks/{prep}")).status_code == 200
        board = (await c.get(f"/api/v1/projects/{pid}/board")).json()
        assert prep not in {t["id"] for t in board["tasks"]}
        assert board["dependencies"] == []
    async with tx(app) as s:
        assert (await s.get(TaskRow, prep)).deleted_at is None
        assert await s.get(TaskDependencyRow, (paint, prep)) is not None


async def test_checklist_groups_and_permissions(app, household):
    owner = await household.person("Dana", "admin")
    rosa = await household.person("Rosa", "member")
    ben = await household.person("Ben", "member")
    yard = await add_team(app, "Yard Crew", [rosa])

    async with tx(app) as s:
        kitchen = ProjectRow(name="Kitchen", owner_user_id=owner, **SCOPE)
        backyard = ProjectRow(name="backyard", owner_user_id=owner, **SCOPE)
        day2 = ProjectRow(
            name="Work Day 2",
            type="workday",
            date=date(2026, 7, 20),
            start_time=time(9),
            owner_user_id=owner,
            **SCOPE,
        )  # noqa: E501
        day1 = ProjectRow(
            name="Work Day 1", type="workday", date=date(2026, 7, 18), owner_user_id=owner, **SCOPE
        )  # noqa: E501
        s.add_all([kitchen, backyard, day2, day1])
        await s.flush()
        ids = {p.name: p.id for p in (kitchen, backyard, day2, day1)}

    masters = {}
    for name, project in (
        ("Paint", "Kitchen"),
        ("Mulch", "backyard"),
        ("Edge", "Work Day 2"),
        ("Sort", "Work Day 1"),
        ("Loose", None),
    ):
        masters[name] = await add_task(
            app, household, owner, name, project_id=ids[project] if project else None
        )

    async def copy(title: str, **fields) -> str:
        return await add_task(
            app, household, rosa, title, personal=True, source_task_id=masters.get(title),
            status=fields.pop("status", "assigned"), **fields,
        )  # fmt: skip

    await copy("Paint", assigned_to_user_id=rosa, due_date=date(2026, 7, 20), color="blue")
    await copy("Mulch", assigned_team_id=yard)
    await copy("Edge", assigned_to_user_id=rosa)
    await copy("Sort", assigned_to_user_id=rosa, due_date=date(2026, 7, 16))
    await copy("Loose", assigned_to_user_id=rosa, color="not-a-color")
    await copy("Paint", assigned_to_user_id=rosa, status="done")  # closed: left out
    await copy("Errand", assigned_to_user_id=rosa)  # no master: loose
    await copy("Paint", assigned_to_user_id=ben)  # someone else's

    async with await household.client_for(rosa) as c:
        data = (await c.get("/api/v1/checklist")).json()
        assert data["personName"] == "Rosa"
        assert data["generatedAt"].startswith("2026-07-15T17:00:00")
        groups = [(g["kind"], g["name"], [t["title"] for t in g["tasks"]]) for g in data["groups"]]
        assert groups == [
            ("project", "backyard", ["Mulch"]),
            ("project", "Kitchen", ["Paint"]),
            ("workday", "Work Day 1", ["Sort"]),
            ("workday", "Work Day 2", ["Edge"]),
            ("loose", "Other tasks", ["Errand", "Loose"]),
        ]
        paint = data["groups"][1]["tasks"][0]
        assert paint["color"] == "blue" and paint["dueDate"] == "2026-07-20"
        assert data["groups"][2]["date"] == "2026-07-18"
        assert data["groups"][4]["tasks"][1]["color"] is None
        # Only an admin prints someone else's.
        assert (await c.get("/api/v1/checklist", params={"userId": ben})).status_code == 403
        assert (await c.get("/api/v1/projects/team-ids")).json() == [yard]
        r = await c.get("/api/v1/projects/team-ids", params={"userId": ben})
        assert r.status_code == 403

    async with await household.client_for(owner) as c:
        data = (await c.get("/api/v1/checklist", params={"userId": ben})).json()
        assert data["personName"] == "Ben"
        assert [g["tasks"][0]["title"] for g in data["groups"]] == ["Paint"]
        assert (await c.get("/api/v1/projects/team-ids", params={"userId": rosa})).json() == [yard]
        empty = (await c.get("/api/v1/checklist")).json()
        assert empty["groups"] == [] and empty["personName"] == "Dana"


async def test_project_tasks_endpoint(app, household):
    owner = await household.person("Dana", "admin")
    luz = await household.person("Luz", "member")
    stranger = await household.person("Stan", "member")
    first = await add_task(app, household, owner, "First")
    gone = await add_task(app, household, owner, "Deleted")
    async with await household.client_for(owner) as c:
        pid = await new_project(c)
        await c.post(f"/api/v1/projects/{pid}/tasks", json={"taskId": first})
        await c.post(f"/api/v1/projects/{pid}/tasks", json={"taskId": gone})
        await c.post(f"/api/v1/projects/{pid}/members", json={"userId": luz})
    async with tx(app) as s:
        (await s.get(TaskRow, gone)).deleted_at = app.state.container.clock.now()
    async with await household.client_for(owner) as c:
        tasks = (await c.get(f"/api/v1/projects/{pid}/tasks")).json()
        assert [t["id"] for t in tasks] == [first]
        assert tasks[0]["projectId"] == pid and "urgency" in tasks[0] and "quadrant" in tasks[0]
    async with await household.client_for(luz) as c:
        assert [t["id"] for t in (await c.get(f"/api/v1/projects/{pid}/tasks")).json()] == [first]
    async with await household.client_for(stranger) as c:
        assert (await c.get(f"/api/v1/projects/{pid}/tasks")).status_code == 404
        assert (await c.get("/api/v1/projects/nope/tasks")).status_code == 404
