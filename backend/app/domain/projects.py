"""Projects: grouped tasks with soft dependencies, shared with people and teams.

A project belongs to the admin who made it. Only that admin changes it (name,
status, notes, tasks, dependencies, members); another admin sees "Project not
found", as before. Membership (a person, or a team they're on) lets someone
see the project read-only and check off their own copies of its tasks.

Dependencies are soft: a task that waits for another is never blocked, the
screens just show "Blocked by N". Both ends must be in the same project and an
edge may not close a loop.

The printable checklist groups a person's open worker copies by the project
their master task is in (projects, then work days by date, then the rest).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Literal, Protocol

from .clock import Clock
from .errors import AdminRequired, Conflict, Forbidden, NotFound, ValidationFailed
from .models import Principal, Scope
from .ports import AuditLog
from .task_view import TaskView

ProjectType = Literal["project", "workday"]
ProjectStatus = Literal["active", "done", "archived"]
PROJECT_TYPES: tuple[str, ...] = ("project", "workday")
PROJECT_STATUSES: tuple[str, ...] = ("active", "done", "archived")
CLOSED_STATUSES: tuple[str, ...] = ("done", "verified", "paid")

NAME_MAX = 120
NOTES_MAX = 4000
NOT_FOUND = "Project not found"


@dataclass(frozen=True)
class Project:
    id: str
    name: str
    type: str
    notes: str | None
    status: str
    owner_user_id: str
    date: date | None
    start_time: time | None
    end_time: time | None
    task_count: int
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class ProjectMember:
    """A ``project_members`` row: ``ref_id`` is the user or team id, per ``kind``."""

    id: str
    kind: Literal["user", "team"]
    ref_id: str
    name: str | None


@dataclass(frozen=True)
class DepEdge:
    """``task_id`` waits for ``depends_on_task_id``."""

    task_id: str
    depends_on_task_id: str


@dataclass(frozen=True)
class MemberCopy:
    id: str
    status: str


@dataclass(frozen=True)
class Candidate:
    id: str
    title: str
    status: str


@dataclass
class ProjectBoard:
    """Everything the project page needs, for the owner's view or a member's."""

    project: Project
    is_owner: bool
    tasks: list[TaskView]
    dependencies: list[DepEdge]
    # Owner view only.
    members: list[ProjectMember] = field(default_factory=list)
    candidates: list[Candidate] = field(default_factory=list)
    # Member view only: master task id -> the viewer's own copy of it.
    my_copies: dict[str, MemberCopy] = field(default_factory=dict)


# ---------------------------------------------------------------- checklist


@dataclass(frozen=True)
class ChecklistTask:
    id: str
    title: str
    color: str | None
    due_date: date | None
    value_cents: int | None
    status: str
    # The master's project, if any (not sent to the screen).
    project_id: str | None = None


@dataclass(frozen=True)
class ChecklistProject:
    id: str
    name: str
    type: str
    date: date | None


@dataclass
class ChecklistGroup:
    kind: Literal["project", "workday", "loose"]
    id: str | None
    name: str
    date: date | None
    tasks: list[ChecklistTask]


@dataclass
class Checklist:
    person_name: str | None
    generated_at: datetime
    groups: list[ChecklistGroup]


def group_checklist(
    tasks: Sequence[ChecklistTask], projects: dict[str, ChecklistProject]
) -> list[ChecklistGroup]:
    """Projects by name, then work days by date, then "Other tasks"; task order is kept."""
    by_project: dict[str, list[ChecklistTask]] = {}
    loose: list[ChecklistTask] = []
    for t in tasks:
        if t.project_id and t.project_id in projects:
            by_project.setdefault(t.project_id, []).append(t)
        else:
            loose.append(t)
    project_groups: list[ChecklistGroup] = []
    workday_groups: list[ChecklistGroup] = []
    for pid, items in by_project.items():
        meta = projects[pid]
        is_workday = meta.type == "workday"
        group = ChecklistGroup(
            kind="workday" if is_workday else "project",
            id=pid,
            name=meta.name,
            date=meta.date,
            tasks=items,
        )
        (workday_groups if is_workday else project_groups).append(group)
    project_groups.sort(key=lambda g: g.name.casefold())
    workday_groups.sort(key=lambda g: g.date.isoformat() if g.date else "")
    groups = [*project_groups, *workday_groups]
    if loose:
        groups.append(ChecklistGroup("loose", None, "Other tasks", None, loose))
    return groups


def order_checklist_tasks(tasks: Iterable[ChecklistTask]) -> list[ChecklistTask]:
    """Due date ascending with undated last, then title (the old SQL order)."""
    return sorted(tasks, key=lambda t: (t.due_date is None, t.due_date or date.min, t.title))


# ---------------------------------------------------------------- dependencies


def would_create_cycle(edges: Iterable[DepEdge], task_id: str, depends_on_task_id: str) -> bool:
    """True for a self-edge, or when ``depends_on_task_id`` already reaches ``task_id``."""
    if task_id == depends_on_task_id:
        return True
    adj: dict[str, list[str]] = {}
    for e in edges:
        adj.setdefault(e.task_id, []).append(e.depends_on_task_id)
    seen: set[str] = set()
    stack = [depends_on_task_id]
    while stack:
        n = stack.pop()
        if n == task_id:
            return True
        if n in seen:
            continue
        seen.add(n)
        stack.extend(adj.get(n, ()))
    return False


# ---------------------------------------------------------------- repository


class ProjectRepository(Protocol):
    async def get(self, scope: Scope, project_id: str) -> Project | None: ...

    async def list_owned(self, scope: Scope, owner_id: str) -> list[Project]:
        """Newest-updated first, with live (non-deleted) task counts."""
        ...

    async def list_visible(self, scope: Scope, user_id: str) -> list[Project]:
        """Not archived, where the person is a member directly or through a team."""
        ...

    async def visible_ids(self, scope: Scope, user_id: str) -> set[str]: ...

    async def team_ids(self, scope: Scope, user_id: str) -> list[str]: ...

    async def create(
        self, scope: Scope, *, name: str, type: str, owner_id: str, at: datetime
    ) -> str: ...

    async def update(self, scope: Scope, project_id: str, at: datetime, **patch: object) -> None:
        """Set the given columns and ``updated_at``."""
        ...

    async def task_exists(self, scope: Scope, task_id: str) -> bool:
        """A live (not deleted) task in this household."""
        ...

    async def set_task_project(
        self, scope: Scope, task_id: str, project_id: str | None, at: datetime
    ) -> None: ...

    async def project_task_ids(self, scope: Scope, project_id: str) -> set[str]: ...

    async def dependencies(self, scope: Scope, project_id: str) -> list[DepEdge]:
        """Edges whose both ends are live tasks of this project."""
        ...

    async def add_dependency(self, task_id: str, depends_on_task_id: str, at: datetime) -> None:
        """Idempotent."""
        ...

    async def remove_dependency(self, task_id: str, depends_on_task_id: str) -> None: ...

    async def members(self, scope: Scope, project_id: str) -> list[ProjectMember]: ...

    async def user_exists(self, user_id: str) -> bool: ...

    async def team_exists(self, scope: Scope, team_id: str) -> bool: ...

    async def add_member(
        self, project_id: str, *, user_id: str | None, team_id: str | None, at: datetime
    ) -> None:
        """Idempotent (one row per person or team)."""
        ...

    async def remove_member(self, project_id: str, member_row_id: str) -> None: ...

    async def project_tasks(self, scope: Scope, project_id: str) -> list[TaskView]:
        """Live tasks of the project, newest first."""
        ...

    async def unfiled_master_tasks(self, scope: Scope, owner_id: str) -> list[Candidate]:
        """The owner's live master-list tasks in no project, newest first."""
        ...

    async def member_copies(
        self, scope: Scope, user_id: str, master_ids: Sequence[str]
    ) -> dict[str, MemberCopy]:
        """master id -> the person's live copy (assigned to them or one of their teams)."""
        ...

    async def person_name(self, user_id: str) -> str | None:
        """Name, else email."""
        ...

    async def open_copies(self, scope: Scope, user_id: str) -> list[ChecklistTask]:
        """Live, not-closed tasks assigned to the person or one of their teams,
        with ``project_id`` set from each copy's master."""
        ...

    async def checklist_projects(
        self, scope: Scope, ids: Iterable[str]
    ) -> dict[str, ChecklistProject]: ...


# ---------------------------------------------------------------- service


def clean_name(name: str) -> str:
    n = (name or "").strip()
    if not n:
        raise ValidationFailed("Name is required", key="stax.error.name_required")
    if len(n) > NAME_MAX:
        raise ValidationFailed("Name is too long", key="stax.error.name_too_long")
    return n


def _require_id(value: str | None, message: str, *, key: str) -> str:
    if not value:
        raise ValidationFailed(message, key=key)
    return value


class ProjectService:
    def __init__(self, repo: ProjectRepository, clock: Clock, audit: AuditLog) -> None:
        self.repo = repo
        self.clock = clock
        self.audit = audit

    # ---- reads ----

    async def list_for(self, scope: Scope, user: Principal) -> list[Project]:
        """Admins see the projects they own; everyone else the ones they're part of."""
        if user.is_admin:
            return await self.repo.list_owned(scope, user.id)
        return await self.repo.list_visible(scope, user.id)

    async def _viewable(self, scope: Scope, user: Principal, project_id: str) -> Project:
        project = await self.repo.get(scope, project_id)
        if project is None:
            raise NotFound(NOT_FOUND, key="stax.error.project_not_found")
        if self._owns(user, project):
            return project
        if project_id not in await self.repo.visible_ids(scope, user.id):
            raise NotFound(NOT_FOUND, key="stax.error.project_not_found")
        return project

    @staticmethod
    def _owns(user: Principal, project: Project) -> bool:
        return user.is_admin and project.owner_user_id == user.id

    async def board(self, scope: Scope, user: Principal, project_id: str) -> ProjectBoard:
        project = await self._viewable(scope, user, project_id)
        tasks = await self.repo.project_tasks(scope, project_id)
        deps = await self.repo.dependencies(scope, project_id)
        board = ProjectBoard(
            project=project, is_owner=self._owns(user, project), tasks=tasks, dependencies=deps
        )
        if board.is_owner:
            board.members = await self.repo.members(scope, project_id)
            board.candidates = await self.repo.unfiled_master_tasks(scope, user.id)
        else:
            board.my_copies = await self.repo.member_copies(scope, user.id, [t.id for t in tasks])
        return board

    async def tasks(self, scope: Scope, user: Principal, project_id: str) -> list[TaskView]:
        """A project's live tasks, newest first, for anyone who may see the project."""
        await self._viewable(scope, user, project_id)
        return await self.repo.project_tasks(scope, project_id)

    async def checklist(
        self, scope: Scope, user: Principal, target_user_id: str | None
    ) -> Checklist:
        """A person's open tasks. Only an admin may print someone else's."""
        target = target_user_id or user.id
        if target != user.id and not user.is_admin:
            raise Forbidden(
                "Only an admin can print someone else's checklist",
                key="stax.error.admin_only_others_checklist",
            )
        copies = order_checklist_tasks(await self.repo.open_copies(scope, target))
        projects = await self.repo.checklist_projects(
            scope, {c.project_id for c in copies if c.project_id}
        )
        return Checklist(
            person_name=await self.repo.person_name(target),
            generated_at=self.clock.now(),
            groups=group_checklist(copies, projects),
        )

    async def team_ids(self, scope: Scope, user: Principal, user_id: str) -> list[str]:
        if user_id != user.id and not user.is_admin:
            raise Forbidden(
                "Only an admin can look up someone else's teams",
                key="stax.error.admin_only_others_teams",
            )
        return await self.repo.team_ids(scope, user_id)

    # ---- owner actions ----

    async def _owned(self, scope: Scope, user: Principal, project_id: str | None) -> Project:
        if not user.is_admin:
            raise AdminRequired("Only an admin can do that", key="stax.error.admin_only")
        pid = _require_id(project_id, "Missing id", key="stax.error.missing_id")
        project = await self.repo.get(scope, pid)
        if project is None or project.owner_user_id != user.id:
            raise NotFound(NOT_FOUND, key="stax.error.project_not_found")
        return project

    async def create(self, scope: Scope, user: Principal, name: str, type: str) -> str:
        if not user.is_admin:
            raise AdminRequired("Only an admin can do that", key="stax.error.admin_only")
        clean = clean_name(name)
        if type not in PROJECT_TYPES:
            raise ValidationFailed("Invalid project type", key="stax.error.project_type_invalid")
        project_id = await self.repo.create(
            scope, name=clean, type=type, owner_id=user.id, at=self.clock.now()
        )
        await self.audit.record(
            scope, "project.created", "project", project_id, {"name": clean, "type": type}
        )
        return project_id

    async def rename(self, scope: Scope, user: Principal, project_id: str, name: str) -> None:
        if not user.is_admin:
            raise AdminRequired("Only an admin can do that", key="stax.error.admin_only")
        _require_id(project_id, "Missing id", key="stax.error.missing_id")
        clean = clean_name(name)
        await self._owned(scope, user, project_id)
        await self.repo.update(scope, project_id, self.clock.now(), name=clean)
        await self.audit.record(scope, "project.renamed", "project", project_id, {"name": clean})

    async def set_status(self, scope: Scope, user: Principal, project_id: str, status: str) -> None:
        if not user.is_admin:
            raise AdminRequired("Only an admin can do that", key="stax.error.admin_only")
        _require_id(project_id, "Missing id", key="stax.error.missing_id")
        if status not in PROJECT_STATUSES:
            raise ValidationFailed("Invalid status", key="stax.error.status_invalid")
        await self._owned(scope, user, project_id)
        await self.repo.update(scope, project_id, self.clock.now(), status=status)
        await self.audit.record(
            scope, "project.status_changed", "project", project_id, {"status": status}
        )

    async def set_notes(self, scope: Scope, user: Principal, project_id: str, notes: str) -> None:
        await self._owned(scope, user, project_id)
        clean = (notes or "").strip()
        await self.repo.update(
            scope, project_id, self.clock.now(), notes=clean[:NOTES_MAX] if clean else None
        )

    async def add_task(self, scope: Scope, user: Principal, project_id: str, task_id: str) -> None:
        _require_id(task_id, "Missing id", key="stax.error.missing_id")
        await self._owned(scope, user, project_id)
        if not await self.repo.task_exists(scope, task_id):
            raise NotFound("Task not found", key="stax.error.task_not_found")
        await self.repo.set_task_project(scope, task_id, project_id, self.clock.now())
        await self.audit.record(
            scope, "project.task_added", "project", project_id, {"taskId": task_id}
        )

    async def remove_task(
        self, scope: Scope, user: Principal, project_id: str, task_id: str
    ) -> None:
        """Takes the task out of the project; the task itself stays."""
        _require_id(task_id, "Missing id", key="stax.error.missing_id")
        await self._owned(scope, user, project_id)
        if not await self.repo.task_exists(scope, task_id):
            raise NotFound("Task not found", key="stax.error.task_not_found")
        await self.repo.set_task_project(scope, task_id, None, self.clock.now())
        await self.audit.record(
            scope, "project.task_removed", "project", project_id, {"taskId": task_id}
        )

    async def add_dependency(
        self, scope: Scope, user: Principal, project_id: str, task_id: str, depends_on: str
    ) -> None:
        if not task_id or not depends_on:
            raise ValidationFailed("Missing task", key="stax.error.missing_task")
        if task_id == depends_on:
            raise ValidationFailed(
                "A task can't depend on itself", key="stax.error.dependency_self"
            )
        await self._owned(scope, user, project_id)
        ids = await self.repo.project_task_ids(scope, project_id)
        if task_id not in ids or depends_on not in ids:
            raise ValidationFailed(
                "Both tasks must be in this project", key="stax.error.dependency_other_project"
            )
        if would_create_cycle(await self.repo.dependencies(scope, project_id), task_id, depends_on):
            raise Conflict("That would create a dependency loop", key="stax.error.dependency_cycle")
        await self.repo.add_dependency(task_id, depends_on, self.clock.now())
        await self.audit.record(
            scope,
            "task.dependency_added",
            "task",
            task_id,
            {"dependsOnTaskId": depends_on, "projectId": project_id},
        )

    async def remove_dependency(
        self, scope: Scope, user: Principal, project_id: str, task_id: str, depends_on: str
    ) -> None:
        if not task_id or not depends_on:
            raise ValidationFailed("Missing task", key="stax.error.missing_task")
        await self._owned(scope, user, project_id)
        # Only edges inside this project, so the owner can't touch another project's edges.
        ids = await self.repo.project_task_ids(scope, project_id)
        if task_id in ids and depends_on in ids:
            await self.repo.remove_dependency(task_id, depends_on)
        await self.audit.record(
            scope,
            "task.dependency_removed",
            "task",
            task_id,
            {"dependsOnTaskId": depends_on, "projectId": project_id},
        )

    async def add_member(
        self,
        scope: Scope,
        user: Principal,
        project_id: str,
        *,
        user_id: str | None = None,
        team_id: str | None = None,
    ) -> None:
        """Membership grants visibility (a person, or everyone on a team)."""
        if bool(user_id) == bool(team_id):
            raise ValidationFailed("Missing member", key="stax.error.member_missing")
        await self._owned(scope, user, project_id)
        if user_id and not await self.repo.user_exists(user_id):
            raise NotFound("Member not found", key="stax.error.member_not_found")
        if team_id and not await self.repo.team_exists(scope, team_id):
            raise NotFound("Member not found", key="stax.error.member_not_found")
        await self.repo.add_member(
            project_id, user_id=user_id, team_id=team_id, at=self.clock.now()
        )
        meta = {"userId": user_id} if user_id else {"teamId": team_id}
        await self.audit.record(scope, "project.member_added", "project", project_id, meta)

    async def remove_member(
        self, scope: Scope, user: Principal, project_id: str, member_row_id: str
    ) -> None:
        if not member_row_id:
            raise ValidationFailed("Missing member", key="stax.error.member_missing")
        await self._owned(scope, user, project_id)
        await self.repo.remove_member(project_id, member_row_id)
        await self.audit.record(
            scope, "project.member_removed", "project", project_id, {"memberRowId": member_row_id}
        )
