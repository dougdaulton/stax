"""SQL side of chores and the Family circle."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.chores import ChoreView, EarnedChore, FamilyCircle, FamilyMember, Occurrence
from ...domain.clock import Clock
from ...domain.crew import NewTask, TaskRecord
from ...domain.models import Principal, Scope
from ...domain.rules import OPEN_STATUSES
from .base import scoped
from .common import (
    ensure_family_team,
    family_team_id,
    get_principal,
    is_family_member,
)
from .crew import (
    active_admin_ids,
    copy_task_tags,
    insert_task_row,
    live_tasks,
    task_record,
    update_task_row,
)
from .tables import TagRow, TaskOccurrenceRow, TaskRow, TaskTagRow, TeamMemberRow, UserRow
from .task_views import task_views

DEFAULT_TAG_COLOR = "#6b7280"


class SqlChoreRepository:
    def __init__(self, session: AsyncSession, clock: Clock) -> None:
        self.s = session
        self.clock = clock

    async def ensure_family(self, scope: Scope) -> FamilyCircle:
        team_id, list_id = await ensure_family_team(self.s, scope)
        return FamilyCircle(team_id=team_id, list_id=list_id)

    async def is_family_member(self, scope: Scope, user: Principal) -> bool:
        return await is_family_member(self.s, scope, user)

    async def person(self, user_id: str) -> Principal | None:
        return await get_principal(self.s, user_id)

    async def family_members(self, scope: Scope) -> list[FamilyMember]:
        admins = await self.s.execute(
            select(UserRow.id, UserRow.name)
            .where(UserRow.role == "admin", UserRow.deactivated_at.is_(None))
            .order_by(UserRow.created_at)
        )
        out = [FamilyMember(r.id, r.name) for r in admins]
        team_id = await family_team_id(self.s, scope)
        if team_id is not None:
            members = await self.s.execute(
                select(UserRow.id, UserRow.name)
                .join(TeamMemberRow, TeamMemberRow.user_id == UserRow.id)
                .where(TeamMemberRow.team_id == team_id)
                .order_by(UserRow.name)
            )
            seen = {m.id for m in out}
            out += [FamilyMember(r.id, r.name) for r in members if r.id not in seen]
        return out

    async def admin_ids(self) -> list[str]:
        return await active_admin_ids(self.s)

    async def names(self, user_ids: Sequence[str]) -> dict[str, str | None]:
        if not user_ids:
            return {}
        rows = await self.s.execute(
            select(UserRow.id, UserRow.name).where(UserRow.id.in_(list(user_ids)))
        )
        return {r.id: r.name for r in rows}

    async def get_chore(self, scope: Scope, list_id: str, task_id: str) -> TaskRecord | None:
        stmt = live_tasks(scope).where(
            TaskRow.id == task_id, TaskRow.list_id == list_id, TaskRow.kind == "chore"
        )
        row = (await self.s.execute(stmt)).scalar()
        return task_record(row) if row else None

    async def chore_views(
        self, scope: Scope, list_id: str, done_since: datetime
    ) -> list[ChoreView]:
        stmt = live_tasks(scope).where(
            TaskRow.list_id == list_id,
            TaskRow.kind == "chore",
            or_(
                TaskRow.status.in_(OPEN_STATUSES),
                and_(
                    TaskRow.status.in_(("done", "verified")),
                    TaskRow.completed_at >= done_since,
                ),
            ),
        )
        rows = (await self.s.execute(stmt)).scalars().all()
        if not rows:
            return []
        views = await task_views(self.s, rows, self.clock)
        names = await self.names(
            list({r.completed_by_user_id for r in rows if r.completed_by_user_id})
        )
        by_id = {r.id: r for r in rows}
        return [
            ChoreView(
                task=v,
                completed_by_user_id=by_id[v.id].completed_by_user_id,
                completed_by_name=names.get(by_id[v.id].completed_by_user_id or ""),
            )
            for v in views
        ]

    async def earned(self, scope: Scope, list_id: str) -> list[EarnedChore]:
        stmt = scoped(
            select(TaskRow.completed_by_user_id, TaskRow.value_cents, TaskRow.completed_at).where(
                TaskRow.list_id == list_id,
                TaskRow.kind == "chore",
                TaskRow.deleted_at.is_(None),
                TaskRow.completed_by_user_id.is_not(None),
                TaskRow.value_cents.is_not(None),
            ),
            TaskRow,
            scope,
        )
        return [
            EarnedChore(r.completed_by_user_id, r.value_cents, r.completed_at)
            for r in await self.s.execute(stmt)
        ]

    async def insert_task(self, scope: Scope, task: NewTask) -> str:
        return await insert_task_row(self.s, scope, task)

    async def update_task(self, scope: Scope, task_id: str, **values: Any) -> None:
        await update_task_row(self.s, scope, task_id, **values)

    async def add_tags(self, scope: Scope, task_id: str, names: Sequence[str]) -> None:
        clean = list(dict.fromkeys(n.strip().lower() for n in names if n.strip()))
        if not clean:
            return
        existing = {
            r.name: r.id
            for r in await self.s.execute(
                scoped(select(TagRow.id, TagRow.name).where(TagRow.name.in_(clean)), TagRow, scope)
            )
        }
        for name in clean:
            if name not in existing:
                tag = TagRow(
                    name=name,
                    color=DEFAULT_TAG_COLOR,
                    tenant_id=scope.tenant_id,
                    persona_id=scope.persona_id,
                )
                self.s.add(tag)
                await self.s.flush()
                existing[name] = tag.id
            self.s.add(TaskTagRow(task_id=task_id, tag_id=existing[name]))
        await self.s.flush()

    async def copy_tags(self, scope: Scope, from_task_id: str, to_task_id: str) -> None:
        await copy_task_tags(self.s, from_task_id, to_task_id)

    async def add_occurrence(self, scope: Scope, occurrence: Occurrence) -> None:
        self.s.add(
            TaskOccurrenceRow(
                series_id=occurrence.series_id,
                task_id=occurrence.task_id,
                due_date=occurrence.due_date,
                completed_at=occurrence.completed_at,
                was_late=occurrence.was_late,
                completed_by_user_id=occurrence.completed_by_user_id,
                created_at=occurrence.completed_at,
                tenant_id=scope.tenant_id,
                persona_id=scope.persona_id,
            )
        )
        await self.s.flush()
