"""Projects on SQLAlchemy: projects, members, dependencies, the checklist query."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import datetime

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.clock import Clock
from ...domain.models import Scope
from ...domain.projects import (
    CLOSED_STATUSES,
    Candidate,
    ChecklistProject,
    ChecklistTask,
    DepEdge,
    MemberCopy,
    Project,
    ProjectMember,
)
from ...domain.rules import as_task_color
from ...domain.task_view import TaskView
from .base import scoped
from .common import user_names
from .tables import (
    ListRow,
    ProjectMemberRow,
    ProjectRow,
    TaskDependencyRow,
    TaskRow,
    TeamMemberRow,
    TeamRow,
    UserRow,
)
from .task_views import task_views


def _project(r: ProjectRow, task_count: int = 0) -> Project:
    return Project(
        id=r.id,
        name=r.name,
        type=r.type,
        notes=r.notes,
        status=r.status,
        owner_user_id=r.owner_user_id,
        date=r.date,
        start_time=r.start_time,
        end_time=r.end_time,
        task_count=task_count,
        created_at=r.created_at,
        updated_at=r.updated_at,
    )


async def team_ids_for(s: AsyncSession, scope: Scope, user_id: str) -> list[str]:
    """The household teams a person is on (shared with work days and the checklist)."""
    stmt = scoped(
        select(TeamRow.id)
        .join(TeamMemberRow, TeamMemberRow.team_id == TeamRow.id)
        .where(TeamMemberRow.user_id == user_id),
        TeamRow,
        scope,
    )
    return list((await s.execute(stmt)).scalars())


def _assigned_to(user_id: str, team_ids: list[str]):  # type: ignore[no-untyped-def]
    if team_ids:
        return or_(TaskRow.assigned_to_user_id == user_id, TaskRow.assigned_team_id.in_(team_ids))
    return TaskRow.assigned_to_user_id == user_id


class SqlProjectRepository:
    def __init__(self, session: AsyncSession, clock: Clock) -> None:
        self.s = session
        self.clock = clock

    async def _task_counts(self, scope: Scope, ids: Sequence[str]) -> dict[str, int]:
        if not ids:
            return {}
        stmt = scoped(
            select(TaskRow.project_id, func.count())
            .where(TaskRow.project_id.in_(list(ids)), TaskRow.deleted_at.is_(None))
            .group_by(TaskRow.project_id),
            TaskRow,
            scope,
        )
        return {pid: n for pid, n in await self.s.execute(stmt)}

    async def _with_counts(self, scope: Scope, rows: Sequence[ProjectRow]) -> list[Project]:
        counts = await self._task_counts(scope, [r.id for r in rows])
        return [_project(r, counts.get(r.id, 0)) for r in rows]

    async def get(self, scope: Scope, project_id: str) -> Project | None:
        row = (
            await self.s.execute(
                scoped(select(ProjectRow).where(ProjectRow.id == project_id), ProjectRow, scope)
            )
        ).scalar()
        return _project(row) if row else None

    async def list_owned(self, scope: Scope, owner_id: str) -> list[Project]:
        stmt = scoped(
            select(ProjectRow)
            .where(ProjectRow.owner_user_id == owner_id)
            .order_by(ProjectRow.updated_at.desc()),
            ProjectRow,
            scope,
        )
        return await self._with_counts(scope, list((await self.s.execute(stmt)).scalars()))

    async def visible_ids(self, scope: Scope, user_id: str) -> set[str]:
        teams = await team_ids_for(self.s, scope, user_id)
        cond = (
            or_(ProjectMemberRow.user_id == user_id, ProjectMemberRow.team_id.in_(teams))
            if teams
            else ProjectMemberRow.user_id == user_id
        )
        stmt = scoped(
            select(ProjectMemberRow.project_id)
            .join(ProjectRow, ProjectRow.id == ProjectMemberRow.project_id)
            .where(cond),
            ProjectRow,
            scope,
        )
        return set((await self.s.execute(stmt)).scalars())

    async def list_visible(self, scope: Scope, user_id: str) -> list[Project]:
        ids = await self.visible_ids(scope, user_id)
        if not ids:
            return []
        stmt = scoped(
            select(ProjectRow)
            .where(ProjectRow.id.in_(ids), ProjectRow.status != "archived")
            .order_by(ProjectRow.updated_at.desc()),
            ProjectRow,
            scope,
        )
        return await self._with_counts(scope, list((await self.s.execute(stmt)).scalars()))

    async def team_ids(self, scope: Scope, user_id: str) -> list[str]:
        return await team_ids_for(self.s, scope, user_id)

    async def create(
        self, scope: Scope, *, name: str, type: str, owner_id: str, at: datetime
    ) -> str:
        row = ProjectRow(
            name=name,
            type=type,
            owner_user_id=owner_id,
            created_at=at,
            updated_at=at,
            tenant_id=scope.tenant_id,
            persona_id=scope.persona_id,
        )
        self.s.add(row)
        await self.s.flush()
        return row.id

    async def update(self, scope: Scope, project_id: str, at: datetime, **patch: object) -> None:
        await self.s.execute(
            update(ProjectRow)
            .where(
                ProjectRow.id == project_id,
                ProjectRow.tenant_id == scope.tenant_id,
                ProjectRow.persona_id == scope.persona_id,
            )
            .values(**patch, updated_at=at)
        )

    async def task_exists(self, scope: Scope, task_id: str) -> bool:
        stmt = scoped(
            select(TaskRow.id).where(TaskRow.id == task_id, TaskRow.deleted_at.is_(None)),
            TaskRow,
            scope,
        )
        return (await self.s.execute(stmt)).scalar() is not None

    async def set_task_project(
        self, scope: Scope, task_id: str, project_id: str | None, at: datetime
    ) -> None:
        await self.s.execute(
            update(TaskRow)
            .where(
                TaskRow.id == task_id,
                TaskRow.tenant_id == scope.tenant_id,
                TaskRow.persona_id == scope.persona_id,
            )
            .values(project_id=project_id, updated_at=at)
        )

    async def project_task_ids(self, scope: Scope, project_id: str) -> set[str]:
        stmt = scoped(
            select(TaskRow.id).where(
                TaskRow.project_id == project_id, TaskRow.deleted_at.is_(None)
            ),
            TaskRow,
            scope,
        )
        return set((await self.s.execute(stmt)).scalars())

    async def dependencies(self, scope: Scope, project_id: str) -> list[DepEdge]:
        ids = await self.project_task_ids(scope, project_id)
        if not ids:
            return []
        rows = await self.s.execute(
            select(TaskDependencyRow.task_id, TaskDependencyRow.depends_on_task_id)
            .where(
                TaskDependencyRow.task_id.in_(ids),
                TaskDependencyRow.depends_on_task_id.in_(ids),
            )
            .order_by(TaskDependencyRow.created_at)
        )
        return [DepEdge(r.task_id, r.depends_on_task_id) for r in rows]

    async def add_dependency(self, task_id: str, depends_on_task_id: str, at: datetime) -> None:
        if await self.s.get(TaskDependencyRow, (task_id, depends_on_task_id)) is None:
            self.s.add(
                TaskDependencyRow(
                    task_id=task_id, depends_on_task_id=depends_on_task_id, created_at=at
                )
            )
            await self.s.flush()

    async def remove_dependency(self, task_id: str, depends_on_task_id: str) -> None:
        await self.s.execute(
            delete(TaskDependencyRow).where(
                TaskDependencyRow.task_id == task_id,
                TaskDependencyRow.depends_on_task_id == depends_on_task_id,
            )
        )

    async def members(self, scope: Scope, project_id: str) -> list[ProjectMember]:
        rows = list(
            (
                await self.s.execute(
                    select(ProjectMemberRow)
                    .where(ProjectMemberRow.project_id == project_id)
                    .order_by(ProjectMemberRow.created_at)
                )
            ).scalars()
        )
        people = await user_names(self.s, (r.user_id for r in rows))
        team_ids = [r.team_id for r in rows if r.team_id]
        teams: dict[str, str] = {}
        if team_ids:
            stmt = scoped(
                select(TeamRow.id, TeamRow.name).where(TeamRow.id.in_(team_ids)), TeamRow, scope
            )
            teams = {t.id: t.name for t in await self.s.execute(stmt)}
        out: list[ProjectMember] = []
        for r in rows:
            if r.user_id:
                out.append(ProjectMember(r.id, "user", r.user_id, people.get(r.user_id)))
            elif r.team_id:
                out.append(ProjectMember(r.id, "team", r.team_id, teams.get(r.team_id)))
        return out

    async def user_exists(self, user_id: str) -> bool:
        return await self.s.get(UserRow, user_id) is not None

    async def team_exists(self, scope: Scope, team_id: str) -> bool:
        stmt = scoped(select(TeamRow.id).where(TeamRow.id == team_id), TeamRow, scope)
        return (await self.s.execute(stmt)).scalar() is not None

    async def add_member(
        self, project_id: str, *, user_id: str | None, team_id: str | None, at: datetime
    ) -> None:
        col = ProjectMemberRow.user_id if user_id else ProjectMemberRow.team_id
        found = (
            await self.s.execute(
                select(ProjectMemberRow.id).where(
                    ProjectMemberRow.project_id == project_id, col == (user_id or team_id)
                )
            )
        ).scalar()
        if found is None:
            self.s.add(
                ProjectMemberRow(
                    project_id=project_id, user_id=user_id, team_id=team_id, created_at=at
                )
            )
            await self.s.flush()

    async def remove_member(self, project_id: str, member_row_id: str) -> None:
        await self.s.execute(
            delete(ProjectMemberRow).where(
                ProjectMemberRow.id == member_row_id, ProjectMemberRow.project_id == project_id
            )
        )

    async def project_tasks(self, scope: Scope, project_id: str) -> list[TaskView]:
        stmt = scoped(
            select(TaskRow)
            .where(TaskRow.project_id == project_id, TaskRow.deleted_at.is_(None))
            .order_by(TaskRow.created_at.desc()),
            TaskRow,
            scope,
        )
        rows = list((await self.s.execute(stmt)).scalars())
        return await task_views(self.s, rows, self.clock)

    async def unfiled_master_tasks(self, scope: Scope, owner_id: str) -> list[Candidate]:
        master = scoped(
            select(ListRow.id).where(ListRow.type == "master", ListRow.owner_user_id == owner_id),
            ListRow,
            scope,
        )
        list_id = (await self.s.execute(master.limit(1))).scalar()
        if list_id is None:
            return []
        stmt = scoped(
            select(TaskRow.id, TaskRow.title, TaskRow.status)
            .where(
                TaskRow.list_id == list_id,
                TaskRow.deleted_at.is_(None),
                TaskRow.project_id.is_(None),
            )
            .order_by(TaskRow.created_at.desc()),
            TaskRow,
            scope,
        )
        return [Candidate(r.id, r.title, r.status) for r in await self.s.execute(stmt)]

    async def member_copies(
        self, scope: Scope, user_id: str, master_ids: Sequence[str]
    ) -> dict[str, MemberCopy]:
        if not master_ids:
            return {}
        teams = await team_ids_for(self.s, scope, user_id)
        stmt = scoped(
            select(TaskRow.id, TaskRow.source_task_id, TaskRow.status).where(
                TaskRow.source_task_id.in_(list(master_ids)),
                TaskRow.deleted_at.is_(None),
                _assigned_to(user_id, teams),
            ),
            TaskRow,
            scope,
        )
        return {
            r.source_task_id: MemberCopy(r.id, r.status)
            for r in await self.s.execute(stmt)
            if r.source_task_id
        }

    async def person_name(self, user_id: str) -> str | None:
        return (await user_names(self.s, [user_id])).get(user_id)

    async def open_copies(self, scope: Scope, user_id: str) -> list[ChecklistTask]:
        teams = await team_ids_for(self.s, scope, user_id)
        stmt = scoped(
            select(TaskRow).where(
                TaskRow.deleted_at.is_(None),
                TaskRow.status.not_in(CLOSED_STATUSES),
                _assigned_to(user_id, teams),
            ),
            TaskRow,
            scope,
        )
        copies = list((await self.s.execute(stmt)).scalars())
        # The project lives on the master, not on the worker's copy.
        master_ids = {c.source_task_id for c in copies if c.source_task_id}
        master_project: dict[str, str | None] = {}
        if master_ids:
            masters = scoped(
                select(TaskRow.id, TaskRow.project_id).where(TaskRow.id.in_(master_ids)),
                TaskRow,
                scope,
            )
            master_project = {m.id: m.project_id for m in await self.s.execute(masters)}
        return [
            ChecklistTask(
                id=c.id,
                title=c.title,
                color=as_task_color(c.color),
                due_date=c.due_date,
                value_cents=c.value_cents,
                status=c.status,
                project_id=master_project.get(c.source_task_id) if c.source_task_id else None,
            )
            for c in copies
        ]

    async def checklist_projects(
        self, scope: Scope, ids: Iterable[str]
    ) -> dict[str, ChecklistProject]:
        wanted = list(ids)
        if not wanted:
            return {}
        stmt = scoped(
            select(ProjectRow.id, ProjectRow.name, ProjectRow.type, ProjectRow.date).where(
                ProjectRow.id.in_(wanted)
            ),
            ProjectRow,
            scope,
        )
        return {
            p.id: ChecklistProject(p.id, p.name, p.type, p.date) for p in await self.s.execute(stmt)
        }
