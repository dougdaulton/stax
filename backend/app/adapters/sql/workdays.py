"""Work days on SQLAlchemy: workday projects, their invites and stacked tasks."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, time

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.models import Scope
from ...domain.workdays import WorkDayInvite, WorkDayProject, WorkDayTask
from .base import scoped
from .tables import ListRow, ProjectInviteRow, ProjectRow, TaskRow, UserRow


def _workday(r: ProjectRow) -> WorkDayProject:
    return WorkDayProject(
        id=r.id,
        date=r.date,
        start_time=r.start_time,
        end_time=r.end_time,
        notes=r.notes,
        status=r.status,
        owner_user_id=r.owner_user_id,
    )


def _task(r) -> WorkDayTask:  # type: ignore[no-untyped-def]
    return WorkDayTask(id=r.id, title=r.title, value_cents=r.value_cents, priority=r.priority)


class SqlWorkDayRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def recent_workdays(self, scope: Scope, cutoff: date) -> list[WorkDayProject]:
        stmt = scoped(
            select(ProjectRow)
            .where(
                ProjectRow.type == "workday",
                ProjectRow.date.is_not(None),
                or_(ProjectRow.status != "done", ProjectRow.date >= cutoff),
            )
            .order_by(ProjectRow.date, ProjectRow.created_at),
            ProjectRow,
            scope,
        )
        return [_workday(r) for r in (await self.s.execute(stmt)).scalars()]

    async def invited_workdays(
        self, scope: Scope, user_id: str, today: date
    ) -> list[WorkDayProject]:
        stmt = scoped(
            select(ProjectRow)
            .join(ProjectInviteRow, ProjectInviteRow.project_id == ProjectRow.id)
            .where(
                ProjectInviteRow.user_id == user_id,
                ProjectRow.type == "workday",
                ProjectRow.date.is_not(None),
                ProjectRow.date >= today,
                ProjectRow.status.not_in(("archived", "done")),
            )
            .order_by(ProjectRow.date),
            ProjectRow,
            scope,
        )
        return [_workday(r) for r in (await self.s.execute(stmt)).scalars()]

    async def tasks_by_project(
        self, scope: Scope, project_ids: Sequence[str]
    ) -> dict[str, list[WorkDayTask]]:
        out: dict[str, list[WorkDayTask]] = {}
        if not project_ids:
            return out
        stmt = scoped(
            select(
                TaskRow.project_id, TaskRow.id, TaskRow.title, TaskRow.value_cents, TaskRow.priority
            )
            .where(TaskRow.project_id.in_(list(project_ids)), TaskRow.deleted_at.is_(None))
            .order_by(TaskRow.priority, TaskRow.created_at),
            TaskRow,
            scope,
        )
        for r in await self.s.execute(stmt):
            out.setdefault(r.project_id, []).append(_task(r))
        return out

    async def invites_for(self, project_ids: Sequence[str]) -> dict[str, list[WorkDayInvite]]:
        out: dict[str, list[WorkDayInvite]] = {}
        if not project_ids:
            return out
        rows = await self.s.execute(
            select(ProjectInviteRow, UserRow.name)
            .join(UserRow, UserRow.id == ProjectInviteRow.user_id)
            .where(ProjectInviteRow.project_id.in_(list(project_ids)))
            .order_by(UserRow.name)
        )
        for invite, name in rows:
            out.setdefault(invite.project_id, []).append(
                WorkDayInvite(
                    user_id=invite.user_id,
                    name=name,
                    status=invite.status,
                    counter_date=invite.counter_date,
                    counter_note=invite.counter_note,
                )
            )
        return out

    async def plannable_tasks(self, scope: Scope, owner_id: str) -> list[WorkDayTask]:
        master = scoped(
            select(ListRow.id).where(ListRow.type == "master", ListRow.owner_user_id == owner_id),
            ListRow,
            scope,
        )
        list_id = (await self.s.execute(master.limit(1))).scalar()
        if list_id is None:
            return []
        stmt = scoped(
            select(TaskRow.id, TaskRow.title, TaskRow.value_cents, TaskRow.priority)
            .where(
                TaskRow.list_id == list_id,
                TaskRow.status == "backlog",
                TaskRow.assigned_to_user_id.is_(None),
                TaskRow.assigned_team_id.is_(None),
                TaskRow.project_id.is_(None),
                TaskRow.deleted_at.is_(None),
                TaskRow.kind.in_(("work", "pool")),
            )
            .order_by(TaskRow.priority, TaskRow.created_at),
            TaskRow,
            scope,
        )
        return [_task(r) for r in await self.s.execute(stmt)]

    async def get(self, scope: Scope, project_id: str) -> WorkDayProject | None:
        stmt = scoped(select(ProjectRow).where(ProjectRow.id == project_id), ProjectRow, scope)
        row = (await self.s.execute(stmt)).scalar()
        return _workday(row) if row else None

    async def get_owned_workday(
        self, scope: Scope, owner_id: str, project_id: str
    ) -> WorkDayProject | None:
        stmt = scoped(
            select(ProjectRow).where(
                ProjectRow.id == project_id,
                ProjectRow.owner_user_id == owner_id,
                ProjectRow.type == "workday",
            ),
            ProjectRow,
            scope,
        )
        row = (await self.s.execute(stmt)).scalar()
        return _workday(row) if row else None

    async def active_people(self, user_ids: Sequence[str]) -> set[str]:
        if not user_ids:
            return set()
        rows = await self.s.execute(
            select(UserRow.id).where(
                UserRow.id.in_(list(user_ids)), UserRow.deactivated_at.is_(None)
            )
        )
        return set(rows.scalars())

    async def create_workday(
        self,
        scope: Scope,
        *,
        owner_id: str,
        day: date,
        start: time | None,
        end: time | None,
        message: str | None,
        at: datetime,
    ) -> str:
        row = ProjectRow(
            name=f"Work Day {day.isoformat()}",
            type="workday",
            notes=message,
            status="active",
            owner_user_id=owner_id,
            date=day,
            start_time=start,
            end_time=end,
            created_at=at,
            updated_at=at,
            tenant_id=scope.tenant_id,
            persona_id=scope.persona_id,
        )
        self.s.add(row)
        await self.s.flush()
        return row.id

    async def stack_tasks(
        self, scope: Scope, project_id: str, task_ids: Sequence[str], at: datetime
    ) -> None:
        await self.s.execute(
            update(TaskRow)
            .where(
                TaskRow.id.in_(list(task_ids)),
                TaskRow.deleted_at.is_(None),
                TaskRow.tenant_id == scope.tenant_id,
                TaskRow.persona_id == scope.persona_id,
            )
            .values(project_id=project_id, updated_at=at)
        )

    async def add_invites(self, project_id: str, user_ids: Sequence[str], at: datetime) -> None:
        for user_id in user_ids:
            if await self.s.get(ProjectInviteRow, (project_id, user_id)) is None:
                self.s.add(ProjectInviteRow(project_id=project_id, user_id=user_id, created_at=at))
        await self.s.flush()

    async def has_invite(self, project_id: str, user_id: str) -> bool:
        return await self.s.get(ProjectInviteRow, (project_id, user_id)) is not None

    async def set_response(
        self,
        project_id: str,
        user_id: str,
        *,
        status: str,
        counter_date: date | None,
        counter_note: str | None,
        at: datetime,
    ) -> None:
        await self.s.execute(
            update(ProjectInviteRow)
            .where(ProjectInviteRow.project_id == project_id, ProjectInviteRow.user_id == user_id)
            .values(
                status=status, counter_date=counter_date, counter_note=counter_note, responded_at=at
            )
        )

    async def invite_statuses(self, project_id: str) -> list[str]:
        rows = await self.s.execute(
            select(ProjectInviteRow.status).where(ProjectInviteRow.project_id == project_id)
        )
        return list(rows.scalars())

    async def invitee_ids(self, project_id: str) -> list[str]:
        rows = await self.s.execute(
            select(ProjectInviteRow.user_id).where(ProjectInviteRow.project_id == project_id)
        )
        return list(rows.scalars())

    async def reset_invites(self, project_id: str) -> None:
        await self.s.execute(
            update(ProjectInviteRow)
            .where(ProjectInviteRow.project_id == project_id)
            .values(status="invited", counter_date=None, counter_note=None, responded_at=None)
        )

    async def update_project(
        self, scope: Scope, project_id: str, at: datetime, **patch: object
    ) -> None:
        await self.s.execute(
            update(ProjectRow)
            .where(
                ProjectRow.id == project_id,
                ProjectRow.tenant_id == scope.tenant_id,
                ProjectRow.persona_id == scope.persona_id,
            )
            .values(**patch, updated_at=at)
        )
