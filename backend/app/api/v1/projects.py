"""Projects, their members and dependencies, the printable checklist.

Work days, the roadmap and the Settings AI-key card have their own modules;
their routers are included into this module's ``router`` (the one app.py mounts).
"""

from __future__ import annotations

from datetime import date as Date
from datetime import time as Time
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from ...adapters.sql.projects import SqlProjectRepository
from ...domain.projects import ProjectBoard, ProjectService
from ..deps import Audit, ClockDep, CurrentUser, DbSession, TenantScope
from ..schemas import ApiModel, Ok, Timestamp
from ..task_schema import TaskOut, task_out
from . import ai_settings, roadmap, workdays

router = APIRouter(tags=["projects"])


def project_service(s: DbSession, clock: ClockDep, audit: Audit) -> ProjectService:
    return ProjectService(SqlProjectRepository(s, clock), clock, audit)


Projects = Annotated[ProjectService, Depends(project_service)]


# ---------------------------------------------------------------- wire shapes


class ProjectOut(ApiModel):
    id: str
    name: str
    type: str
    notes: str | None
    status: str
    date: Date | None
    start_time: Time | None
    end_time: Time | None
    task_count: int
    created_at: Timestamp
    updated_at: Timestamp


class ProjectMemberOut(ApiModel):
    id: str
    kind: str
    ref_id: str
    name: str | None


class DepEdgeOut(ApiModel):
    task_id: str
    depends_on_task_id: str


class CandidateOut(ApiModel):
    id: str
    title: str
    status: str


class MemberCopyOut(ApiModel):
    id: str
    status: str


class BoardOut(ApiModel):
    project: ProjectOut
    is_owner: bool
    tasks: list[TaskOut]
    dependencies: list[DepEdgeOut]
    members: list[ProjectMemberOut]
    candidates: list[CandidateOut]
    my_copies: dict[str, MemberCopyOut]


class ChecklistTaskOut(ApiModel):
    id: str
    title: str
    color: str | None
    due_date: Date | None
    value_cents: int | None
    status: str


class ChecklistGroupOut(ApiModel):
    kind: str
    id: str | None
    name: str
    date: Date | None
    tasks: list[ChecklistTaskOut]


class ChecklistOut(ApiModel):
    person_name: str | None
    generated_at: Timestamp
    groups: list[ChecklistGroupOut]


class Created(ApiModel):
    id: str


class ProjectIn(ApiModel):
    # Plain strings: the service checks them, so the screens get its messages.
    name: str = ""
    type: str = "project"


class ProjectPatch(ApiModel):
    name: str | None = None
    status: str | None = None
    notes: str | None = None


class TaskRef(ApiModel):
    task_id: str = ""


class DependencyIn(ApiModel):
    task_id: str = ""
    depends_on_task_id: str = ""


class MemberIn(ApiModel):
    user_id: str | None = None
    team_id: str | None = None


def _board(b: ProjectBoard) -> BoardOut:
    return BoardOut(
        project=ProjectOut.model_validate(b.project),
        is_owner=b.is_owner,
        tasks=[task_out(t) for t in b.tasks],
        dependencies=[DepEdgeOut.model_validate(e) for e in b.dependencies],
        members=[ProjectMemberOut.model_validate(m) for m in b.members],
        candidates=[CandidateOut.model_validate(c) for c in b.candidates],
        my_copies={k: MemberCopyOut.model_validate(v) for k, v in b.my_copies.items()},
    )


# ---------------------------------------------------------------- reads


@router.get("/projects", response_model=list[ProjectOut])
async def list_projects(user: CurrentUser, scope: TenantScope, svc: Projects) -> list[ProjectOut]:
    """Admins: the projects they own. Everyone else: the ones they're a member of."""
    return [ProjectOut.model_validate(p) for p in await svc.list_for(scope, user)]


@router.get("/projects/team-ids", response_model=list[str])
async def team_ids(
    user: CurrentUser,
    scope: TenantScope,
    svc: Projects,
    user_id: Annotated[str | None, Query(alias="userId")] = None,
) -> list[str]:
    """The teams a person is on (yourself, or anyone for an admin)."""
    return await svc.team_ids(scope, user, user_id or user.id)


@router.get("/checklist", response_model=ChecklistOut)
async def checklist(
    user: CurrentUser,
    scope: TenantScope,
    svc: Projects,
    user_id: Annotated[str | None, Query(alias="userId")] = None,
) -> ChecklistOut:
    """Open tasks to print: yours, or anyone's for an admin."""
    return ChecklistOut.model_validate(await svc.checklist(scope, user, user_id))


@router.get("/projects/{project_id}", response_model=ProjectOut)
async def get_project(
    project_id: str, user: CurrentUser, scope: TenantScope, svc: Projects
) -> ProjectOut:
    board = await svc.board(scope, user, project_id)
    return ProjectOut.model_validate(board.project)


@router.get("/projects/{project_id}/board", response_model=BoardOut)
async def project_board(
    project_id: str, user: CurrentUser, scope: TenantScope, svc: Projects
) -> BoardOut:
    """The project page: the owner's edit view, or a member's read-only board."""
    return _board(await svc.board(scope, user, project_id))


@router.get("/projects/{project_id}/tasks", response_model=list[TaskOut])
async def project_tasks(
    project_id: str, user: CurrentUser, scope: TenantScope, svc: Projects
) -> list[TaskOut]:
    """The project's live tasks, newest first (404 unless you may see the project)."""
    return [task_out(t) for t in await svc.tasks(scope, user, project_id)]


# ---------------------------------------------------------------- owner actions


@router.post("/projects", response_model=Created, status_code=201)
async def create_project(
    body: ProjectIn, user: CurrentUser, scope: TenantScope, svc: Projects
) -> Created:
    return Created(id=await svc.create(scope, user, body.name, body.type))


@router.patch("/projects/{project_id}", response_model=Ok)
async def update_project(
    project_id: str, body: ProjectPatch, user: CurrentUser, scope: TenantScope, svc: Projects
) -> Ok:
    """Rename, change status and/or set notes (each is checked and audited on its own)."""
    if body.name is not None:
        await svc.rename(scope, user, project_id, body.name)
    if body.status is not None:
        await svc.set_status(scope, user, project_id, body.status)
    if body.notes is not None:
        await svc.set_notes(scope, user, project_id, body.notes)
    return Ok()


@router.post("/projects/{project_id}/tasks", response_model=Ok)
async def add_task(
    project_id: str, body: TaskRef, user: CurrentUser, scope: TenantScope, svc: Projects
) -> Ok:
    await svc.add_task(scope, user, project_id, body.task_id)
    return Ok()


@router.delete("/projects/{project_id}/tasks/{task_id}", response_model=Ok)
async def remove_task(
    project_id: str, task_id: str, user: CurrentUser, scope: TenantScope, svc: Projects
) -> Ok:
    await svc.remove_task(scope, user, project_id, task_id)
    return Ok()


@router.post("/projects/{project_id}/dependencies", response_model=Ok)
async def add_dependency(
    project_id: str, body: DependencyIn, user: CurrentUser, scope: TenantScope, svc: Projects
) -> Ok:
    await svc.add_dependency(scope, user, project_id, body.task_id, body.depends_on_task_id)
    return Ok()


@router.delete("/projects/{project_id}/dependencies/{task_id}/{depends_on_task_id}")
async def remove_dependency(
    project_id: str,
    task_id: str,
    depends_on_task_id: str,
    user: CurrentUser,
    scope: TenantScope,
    svc: Projects,
) -> Ok:
    await svc.remove_dependency(scope, user, project_id, task_id, depends_on_task_id)
    return Ok()


@router.post("/projects/{project_id}/members", response_model=Ok)
async def add_member(
    project_id: str, body: MemberIn, user: CurrentUser, scope: TenantScope, svc: Projects
) -> Ok:
    await svc.add_member(scope, user, project_id, user_id=body.user_id, team_id=body.team_id)
    return Ok()


@router.delete("/projects/{project_id}/members/{member_row_id}", response_model=Ok)
async def remove_member(
    project_id: str, member_row_id: str, user: CurrentUser, scope: TenantScope, svc: Projects
) -> Ok:
    await svc.remove_member(scope, user, project_id, member_row_id)
    return Ok()


router.include_router(workdays.router)
router.include_router(roadmap.router)
router.include_router(ai_settings.router)
