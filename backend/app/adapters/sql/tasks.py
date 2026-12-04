"""The task repository on SQLAlchemy (``core.tasks.TaskRepository``).

Every read of a tenant-scoped table goes through ``scoped()``; writes carry the
caller's ``tenant_id``/``persona_id`` in their WHERE clause, so a task id from
another household is simply not there.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict
from datetime import date, datetime
from typing import Any

from sqlalchemy import Select, and_, delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.clock import Clock
from ...domain.models import Scope
from ...domain.rules import CLOSED_STATUSES, OPEN_STATUSES
from ...domain.task_view import Tag, TaskView
from ...domain.tasks import (
    DEFAULT_TAG_COLOR,
    DatedItem,
    NewTask,
    Occurrence,
    OccurrenceRow,
    SeriesHead,
    TaskFilters,
    TaskRecord,
    UnfiledTask,
)
from .base import new_uuid, scoped
from .common import (
    PERSONAL_LIST_NAME,
    ensure_family_team,
    ensure_master_list,
)
from .tables import (
    ListRow,
    ProjectInviteRow,
    ProjectRow,
    TagRow,
    TaskOccurrenceRow,
    TaskRow,
    TaskTagRow,
    TeamMemberRow,
)
from .task_views import assignee_names, task_views


def _record(r: TaskRow) -> TaskRecord:
    return TaskRecord(
        id=r.id,
        list_id=r.list_id,
        title=r.title,
        notes=r.notes,
        kind=r.kind,
        category=r.category,
        color=r.color,
        priority=r.priority,
        status=r.status,
        value_cents=r.value_cents,
        due_date=r.due_date,
        recurrence_rule=r.recurrence_rule,
        days_of_week=r.days_of_week,
        urgent=r.urgent,
        prioritization_model=r.prioritization_model,
        delay_consequence=r.delay_consequence,
        photo_required=r.photo_required,
        series_id=r.series_id,
        source_task_id=r.source_task_id,
        assigned_to_user_id=r.assigned_to_user_id,
        completed_at=r.completed_at,
        verified_at=r.verified_at,
        created_by=r.created_by,
        project_id=r.project_id,
        assigned_team_id=r.assigned_team_id,
        created_at=r.created_at,
    )


async def team_ids_for(s: AsyncSession, user_id: str) -> list[str]:
    rows = await s.execute(select(TeamMemberRow.team_id).where(TeamMemberRow.user_id == user_id))
    return list(rows.scalars())


class SqlTaskRepository:
    def __init__(self, session: AsyncSession, clock: Clock) -> None:
        self.s = session
        self.clock = clock

    # ---- helpers

    def _live(self, scope: Scope) -> Select[Any]:
        return scoped(select(TaskRow), TaskRow, scope).where(TaskRow.deleted_at.is_(None))

    @staticmethod
    def _in_scope(scope: Scope) -> Any:
        return and_(TaskRow.tenant_id == scope.tenant_id, TaskRow.persona_id == scope.persona_id)

    async def _views(self, stmt: Select[Any]) -> list[TaskView]:
        # populate_existing: a row changed earlier in this request reads fresh.
        rows = list(
            (await self.s.execute(stmt.execution_options(populate_existing=True))).scalars()
        )
        return await task_views(self.s, rows, self.clock)

    async def _assigned_cond(self, user_id: str) -> Any:
        teams = await team_ids_for(self.s, user_id)
        cond = TaskRow.assigned_to_user_id == user_id
        return or_(cond, TaskRow.assigned_team_id.in_(teams)) if teams else cond

    # ---- tasks

    async def find(self, scope: Scope, task_id: str) -> TaskRecord | None:
        stmt = self._live(scope).where(TaskRow.id == task_id)
        row = (await self.s.execute(stmt.execution_options(populate_existing=True))).scalar()
        return _record(row) if row else None

    async def owns_list(self, scope: Scope, user_id: str, list_id: str) -> bool:
        stmt = scoped(
            select(ListRow.id).where(ListRow.id == list_id, ListRow.owner_user_id == user_id),
            ListRow,
            scope,
        )
        return (await self.s.execute(stmt.limit(1))).scalar() is not None

    async def insert(self, scope: Scope, task: NewTask) -> str:
        values = asdict(task)
        values["id"] = values["id"] or new_uuid()
        now = self.clock.now()
        row = TaskRow(
            **values,
            created_at=now,
            updated_at=now,
            tenant_id=scope.tenant_id,
            persona_id=scope.persona_id,
        )
        self.s.add(row)
        await self.s.flush()
        return row.id

    async def update(self, scope: Scope, task_id: str, changes: Mapping[str, Any]) -> None:
        await self.s.execute(
            update(TaskRow).where(TaskRow.id == task_id, self._in_scope(scope)).values(**changes)
        )

    async def mirror_color(
        self, scope: Scope, source_id: str, color: str | None, now: datetime
    ) -> None:
        await self.s.execute(
            update(TaskRow)
            .where(
                TaskRow.source_task_id == source_id,
                TaskRow.deleted_at.is_(None),
                self._in_scope(scope),
            )
            .values(color=color, updated_at=now)
        )

    async def add_occurrence(self, scope: Scope, occ: Occurrence) -> None:
        await self.s.execute(
            delete(TaskOccurrenceRow).where(
                TaskOccurrenceRow.task_id == occ.task_id,
                TaskOccurrenceRow.tenant_id == scope.tenant_id,
                TaskOccurrenceRow.persona_id == scope.persona_id,
            )
        )
        self.s.add(
            TaskOccurrenceRow(
                **asdict(occ),
                created_at=self.clock.now(),
                tenant_id=scope.tenant_id,
                persona_id=scope.persona_id,
            )
        )
        await self.s.flush()

    async def latest_in_series(self, scope: Scope, series_id: str) -> TaskRecord | None:
        stmt = (
            self._live(scope)
            .where(or_(TaskRow.series_id == series_id, TaskRow.id == series_id))
            # A series lives on its master list; copies on workers' lists aren't instances.
            .where(TaskRow.source_task_id.is_(None))
            .order_by(TaskRow.created_at.desc(), TaskRow.id.desc())
            .limit(1)
        )
        row = (await self.s.execute(stmt.execution_options(populate_existing=True))).scalar()
        return _record(row) if row else None

    # ---- lists

    async def master_list_id(self, scope: Scope, owner_id: str) -> str | None:
        stmt = scoped(
            select(ListRow.id).where(ListRow.type == "master", ListRow.owner_user_id == owner_id),
            ListRow,
            scope,
        )
        return (await self.s.execute(stmt.limit(1))).scalar()

    async def ensure_master_list(self, scope: Scope, owner_id: str) -> str:
        return await ensure_master_list(self.s, scope, owner_id)

    async def ensure_personal_list(self, scope: Scope, user_id: str, name: str | None) -> str:
        """Like ``common.ensure_personal_list``, but a new list may take a given name."""
        stmt = scoped(
            select(ListRow.id).where(ListRow.type == "personal", ListRow.owner_user_id == user_id),
            ListRow,
            scope,
        )
        found = (await self.s.execute(stmt.limit(1))).scalar()
        if found:
            return found
        row = ListRow(
            name=name or PERSONAL_LIST_NAME,
            type="personal",
            owner_user_id=user_id,
            tenant_id=scope.tenant_id,
            persona_id=scope.persona_id,
        )
        self.s.add(row)
        await self.s.flush()
        return row.id

    async def ensure_family_list(self, scope: Scope) -> str:
        return (await ensure_family_team(self.s, scope))[1]

    # ---- tags

    async def ensure_tags(self, scope: Scope, names: Sequence[str]) -> dict[str, str]:
        if not names:
            return {}
        stmt = scoped(select(TagRow.name, TagRow.id).where(TagRow.name.in_(names)), TagRow, scope)
        have = {r.name: r.id for r in await self.s.execute(stmt)}
        for name in names:
            if name not in have:
                row = TagRow(
                    name=name,
                    color=DEFAULT_TAG_COLOR,
                    tenant_id=scope.tenant_id,
                    persona_id=scope.persona_id,
                )
                self.s.add(row)
                await self.s.flush()
                have[name] = row.id
        return have

    async def link_tags(self, task_id: str, tag_ids: Sequence[str]) -> None:
        for tag_id in dict.fromkeys(tag_ids):
            self.s.add(TaskTagRow(task_id=task_id, tag_id=tag_id))
        await self.s.flush()

    async def sync_tags(self, scope: Scope, task_id: str, names: Sequence[str]) -> None:
        want = set((await self.ensure_tags(scope, names)).values())
        have = set(
            (
                await self.s.execute(select(TaskTagRow.tag_id).where(TaskTagRow.task_id == task_id))
            ).scalars()
        )
        if want - have:
            await self.link_tags(task_id, [t for t in want if t not in have])
        gone = have - want
        if gone:
            await self.s.execute(
                delete(TaskTagRow).where(TaskTagRow.task_id == task_id, TaskTagRow.tag_id.in_(gone))
            )

    async def copy_tags(self, from_task_id: str, to_task_id: str) -> None:
        ids = (
            await self.s.execute(
                select(TaskTagRow.tag_id).where(TaskTagRow.task_id == from_task_id)
            )
        ).scalars()
        await self.link_tags(to_task_id, list(ids))

    async def all_tags(self, scope: Scope) -> list[Tag]:
        stmt = scoped(select(TagRow), TagRow, scope).order_by(TagRow.name)
        return [Tag(id=t.id, name=t.name, color=t.color) for t in (await self.s.scalars(stmt))]

    # ---- reads

    async def views(self, scope: Scope, task_ids: Sequence[str]) -> list[TaskView]:
        if not task_ids:
            return []
        found = await self._views(self._live(scope).where(TaskRow.id.in_(list(task_ids))))
        by_id = {v.id: v for v in found}
        return [by_id[i] for i in task_ids if i in by_id]

    async def list_master(self, scope: Scope, list_id: str, f: TaskFilters) -> list[TaskView]:
        stmt = self._live(scope).where(TaskRow.list_id == list_id)
        if f.status == "open":
            stmt = stmt.where(TaskRow.status.in_(OPEN_STATUSES))
        elif f.status != "all":
            stmt = stmt.where(TaskRow.status == f.status)
        if f.priority:
            stmt = stmt.where(TaskRow.priority == f.priority)
        if f.category:
            stmt = stmt.where(TaskRow.category == f.category)
        if f.search:
            q = f"%{f.search}%"
            stmt = stmt.where(or_(TaskRow.title.ilike(q), TaskRow.notes.ilike(q)))
        if f.needs_assignment:
            stmt = stmt.where(
                TaskRow.status == "backlog",
                TaskRow.assigned_to_user_id.is_(None),
                TaskRow.assigned_team_id.is_(None),
            )
        if f.tag:
            tagged = scoped(
                select(TaskTagRow.task_id)
                .join(TagRow, TagRow.id == TaskTagRow.tag_id)
                .where(TagRow.name == f.tag),
                TagRow,
                scope,
            )
            stmt = stmt.where(TaskRow.id.in_(tagged))
        if f.sort == "due":
            stmt = stmt.order_by(TaskRow.due_date.asc().nulls_last(), TaskRow.created_at.desc())
        elif f.sort == "value":
            stmt = stmt.order_by(TaskRow.value_cents.desc().nulls_last(), TaskRow.created_at.desc())
        else:
            stmt = stmt.order_by(TaskRow.created_at.desc())
        return await self._views(stmt)

    async def categories(self, scope: Scope, list_id: str) -> list[str]:
        stmt = (
            scoped(select(TaskRow.category).distinct(), TaskRow, scope)
            .where(TaskRow.list_id == list_id, TaskRow.deleted_at.is_(None))
            .order_by(TaskRow.category)
        )
        return [c for c in (await self.s.execute(stmt)).scalars() if c]

    async def unfiled(self, scope: Scope, list_id: str) -> list[UnfiledTask]:
        stmt = (
            scoped(select(TaskRow.id, TaskRow.title, TaskRow.status), TaskRow, scope)
            .where(
                TaskRow.list_id == list_id,
                TaskRow.deleted_at.is_(None),
                TaskRow.project_id.is_(None),
            )
            .order_by(TaskRow.created_at.desc())
        )
        return [UnfiledTask(r.id, r.title, r.status) for r in await self.s.execute(stmt)]

    async def open_in_list(self, scope: Scope, list_id: str) -> list[TaskView]:
        stmt = (
            self._live(scope)
            .where(TaskRow.list_id == list_id, TaskRow.status.not_in(CLOSED_STATUSES))
            .order_by(TaskRow.created_at.desc())
        )
        return await self._views(stmt)

    async def open_assigned_to(self, scope: Scope, user_id: str) -> list[TaskView]:
        stmt = (
            self._live(scope)
            .where(TaskRow.status.not_in(CLOSED_STATUSES), await self._assigned_cond(user_id))
            .order_by(TaskRow.created_at.desc())
        )
        return await self._views(stmt)

    # ---- patterns

    async def series_heads(self, scope: Scope) -> list[SeriesHead]:
        rows = list(
            (
                await self.s.execute(self._live(scope).where(TaskRow.series_id.is_not(None)))
            ).scalars()
        )
        names = await assignee_names(self.s, rows)
        return [
            SeriesHead(
                series_id=r.series_id or "",
                title=r.title,
                assignee_name=names.get(r.id),
                created_at=r.created_at,
            )
            for r in rows
        ]

    async def occurrences(self, scope: Scope, series_ids: Sequence[str]) -> list[OccurrenceRow]:
        if not series_ids:
            return []
        stmt = (
            scoped(select(TaskOccurrenceRow), TaskOccurrenceRow, scope)
            .where(TaskOccurrenceRow.series_id.in_(list(series_ids)))
            .order_by(TaskOccurrenceRow.due_date, TaskOccurrenceRow.created_at)
        )
        return [
            OccurrenceRow(id=o.id, series_id=o.series_id, due_date=o.due_date, was_late=o.was_late)
            for o in await self.s.scalars(stmt)
        ]

    # ---- calendar

    def _workdays(self, scope: Scope, start: date, end: date) -> Select[Any]:
        return scoped(
            select(ProjectRow.id, ProjectRow.name, ProjectRow.date), ProjectRow, scope
        ).where(
            ProjectRow.type == "workday",
            ProjectRow.status != "archived",
            ProjectRow.date >= start,
            ProjectRow.date <= end,
        )

    async def owned_workdays(
        self, scope: Scope, owner_id: str, start: date, end: date
    ) -> list[DatedItem]:
        stmt = self._workdays(scope, start, end).where(ProjectRow.owner_user_id == owner_id)
        return [DatedItem(r.id, r.name, r.date) for r in await self.s.execute(stmt) if r.date]

    async def invited_workdays(
        self, scope: Scope, user_id: str, start: date, end: date
    ) -> list[DatedItem]:
        stmt = (
            self._workdays(scope, start, end)
            .join(ProjectInviteRow, ProjectInviteRow.project_id == ProjectRow.id)
            .where(ProjectInviteRow.user_id == user_id)
        )
        return [DatedItem(r.id, r.name, r.date) for r in await self.s.execute(stmt) if r.date]

    def _dated(self, scope: Scope, start: date, end: date) -> Select[Any]:
        return scoped(
            select(TaskRow.id, TaskRow.title, TaskRow.due_date, TaskRow.value_cents),
            TaskRow,
            scope,
        ).where(TaskRow.deleted_at.is_(None), TaskRow.due_date >= start, TaskRow.due_date <= end)

    async def dated_in_list(
        self, scope: Scope, list_id: str, start: date, end: date
    ) -> list[DatedItem]:
        stmt = self._dated(scope, start, end).where(TaskRow.list_id == list_id)
        return [
            DatedItem(r.id, r.title, r.due_date, r.value_cents) for r in await self.s.execute(stmt)
        ]

    async def dated_assigned_to(
        self, scope: Scope, user_id: str, start: date, end: date
    ) -> list[DatedItem]:
        stmt = self._dated(scope, start, end).where(await self._assigned_cond(user_id))
        return [
            DatedItem(r.id, r.title, r.due_date, r.value_cents) for r in await self.s.execute(stmt)
        ]
