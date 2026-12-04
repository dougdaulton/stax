"""SQL side of the crew domain: tasks as assignments and jobs, teams, payments."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.clock import Clock
from ...domain.crew import AccessFacts, NewPayment, NewTask, PaymentRecord, TaskRecord
from ...domain.models import Principal, Scope
from ...domain.task_view import TaskView
from .base import scoped
from .common import (
    ensure_personal_list,
    ensure_team_list,
    principal_from_row,
    user_names,
)
from .tables import (
    ListRow,
    PaymentRow,
    TaskMediaRow,
    TaskRow,
    TaskTagRow,
    TeamMemberRow,
    TeamRow,
    UserRow,
)
from .task_views import task_views

__all__ = ["SqlCrewRepository", "SqlTaskAccess", "task_record"]


def task_record(r: TaskRow) -> TaskRecord:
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
        photo_required=r.photo_required,
        source_task_id=r.source_task_id,
        series_id=r.series_id,
        assigned_to_user_id=r.assigned_to_user_id,
        assigned_team_id=r.assigned_team_id,
        completed_at=r.completed_at,
        completed_by_user_id=r.completed_by_user_id,
        created_by=r.created_by,
        created_at=r.created_at,
    )


def live_tasks(scope: Scope) -> Any:
    """``SELECT tasks`` in scope, minus soft-deleted rows."""
    return scoped(select(TaskRow).where(TaskRow.deleted_at.is_(None)), TaskRow, scope)


async def get_task_row(s: AsyncSession, scope: Scope, task_id: str) -> TaskRow | None:
    return (await s.execute(live_tasks(scope).where(TaskRow.id == task_id))).scalar()


async def insert_task_row(s: AsyncSession, scope: Scope, t: NewTask) -> str:
    row = TaskRow(
        list_id=t.list_id,
        title=t.title,
        notes=t.notes,
        kind=t.kind,
        category=t.category,
        color=t.color,
        priority=t.priority,
        status=t.status,
        value_cents=t.value_cents,
        due_date=t.due_date,
        recurrence_rule=t.recurrence_rule,
        days_of_week=t.days_of_week,
        photo_required=t.photo_required,
        source_task_id=t.source_task_id,
        series_id=t.series_id,
        assigned_to_user_id=t.assigned_to_user_id,
        assigned_team_id=t.assigned_team_id,
        photo_urls=[],
        created_by=t.created_by,
        created_at=t.created_at,
        updated_at=t.created_at,
        tenant_id=scope.tenant_id,
        persona_id=scope.persona_id,
    )
    if t.id:
        row.id = t.id
    s.add(row)
    await s.flush()
    return row.id


async def update_task_row(s: AsyncSession, scope: Scope, task_id: str, **values: Any) -> None:
    await s.execute(
        update(TaskRow)
        .where(
            TaskRow.id == task_id,
            TaskRow.tenant_id == scope.tenant_id,
            TaskRow.persona_id == scope.persona_id,
        )
        .values(**values)
    )


async def copy_task_tags(s: AsyncSession, from_task_id: str, to_task_id: str) -> None:
    tag_ids = (
        await s.execute(select(TaskTagRow.tag_id).where(TaskTagRow.task_id == from_task_id))
    ).scalars()
    for tag_id in tag_ids:
        s.add(TaskTagRow(task_id=to_task_id, tag_id=tag_id))
    await s.flush()


async def is_team_member(s: AsyncSession, scope: Scope, team_id: str, user_id: str) -> bool:
    stmt = scoped(
        select(TeamMemberRow.user_id)
        .join(TeamRow, TeamRow.id == TeamMemberRow.team_id)
        .where(TeamMemberRow.team_id == team_id, TeamMemberRow.user_id == user_id),
        TeamRow,
        scope,
    )
    return (await s.execute(stmt.limit(1))).scalar() is not None


async def active_admin_ids(s: AsyncSession) -> list[str]:
    rows = await s.execute(
        select(UserRow.id)
        .where(UserRow.role == "admin", UserRow.deactivated_at.is_(None))
        .order_by(UserRow.created_at)
    )
    return list(rows.scalars())


class SqlTaskAccess:
    """The facts behind "may this person see this task's media and comments"."""

    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def access_facts(self, scope: Scope, task_id: str) -> AccessFacts | None:
        task = await get_task_row(self.s, scope, task_id)
        if task is None:
            return None
        lst = (
            await self.s.execute(
                scoped(select(ListRow).where(ListRow.id == task.list_id), ListRow, scope)
            )
        ).scalar()
        team_id = lst.team_id if lst is not None and lst.type == "team" else None
        return AccessFacts(
            assigned_to_user_id=task.assigned_to_user_id,
            created_by=task.created_by,
            team_list_team_id=team_id,
        )

    async def is_team_member(self, scope: Scope, team_id: str, user_id: str) -> bool:
        return await is_team_member(self.s, scope, team_id, user_id)


class SqlCrewRepository(SqlTaskAccess):
    def __init__(self, session: AsyncSession, clock: Clock) -> None:
        super().__init__(session)
        self.clock = clock

    async def get_task(self, scope: Scope, task_id: str) -> TaskRecord | None:
        row = await get_task_row(self.s, scope, task_id)
        return task_record(row) if row else None

    async def owns_list(self, scope: Scope, list_id: str, user_id: str) -> bool:
        stmt = scoped(
            select(ListRow.id).where(ListRow.id == list_id, ListRow.owner_user_id == user_id),
            ListRow,
            scope,
        )
        return (await self.s.execute(stmt.limit(1))).scalar() is not None

    async def find_live_copy(self, scope: Scope, master_id: str) -> TaskRecord | None:
        stmt = live_tasks(scope).where(
            TaskRow.source_task_id == master_id,
            TaskRow.status != "paid",
            or_(TaskRow.assigned_to_user_id.is_not(None), TaskRow.assigned_team_id.is_not(None)),
        )
        row = (await self.s.execute(stmt.limit(1))).scalar()
        return task_record(row) if row else None

    async def active_person(self, user_id: str) -> Principal | None:
        row = await self.s.get(UserRow, user_id)
        if row is None or row.deactivated_at is not None:
            return None
        return principal_from_row(row)

    async def team_name(self, scope: Scope, team_id: str) -> str | None:
        stmt = scoped(select(TeamRow.name).where(TeamRow.id == team_id), TeamRow, scope)
        return (await self.s.execute(stmt)).scalar()

    async def team_member_ids(self, scope: Scope, team_id: str) -> list[str]:
        stmt = scoped(
            select(TeamMemberRow.user_id)
            .join(TeamRow, TeamRow.id == TeamMemberRow.team_id)
            .where(TeamMemberRow.team_id == team_id),
            TeamRow,
            scope,
        )
        return list((await self.s.execute(stmt)).scalars())

    async def user_team_ids(self, scope: Scope, user_id: str) -> list[str]:
        stmt = scoped(
            select(TeamMemberRow.team_id)
            .join(TeamRow, TeamRow.id == TeamMemberRow.team_id)
            .where(TeamMemberRow.user_id == user_id),
            TeamRow,
            scope,
        )
        return list((await self.s.execute(stmt)).scalars())

    async def ensure_personal_list(self, scope: Scope, user_id: str) -> str:
        return await ensure_personal_list(self.s, scope, user_id)

    async def ensure_team_list(self, scope: Scope, team_id: str, team_name: str) -> str:
        return await ensure_team_list(self.s, scope, team_id, team_name)

    async def insert_task(self, scope: Scope, task: NewTask) -> str:
        return await insert_task_row(self.s, scope, task)

    async def update_task(self, scope: Scope, task_id: str, **values: Any) -> None:
        await update_task_row(self.s, scope, task_id, **values)

    async def copy_tags(self, scope: Scope, from_task_id: str, to_task_id: str) -> None:
        await copy_task_tags(self.s, from_task_id, to_task_id)

    async def has_proof_media(self, scope: Scope, task_id: str) -> bool:
        stmt = scoped(
            select(TaskMediaRow.id).where(
                TaskMediaRow.task_id == task_id, TaskMediaRow.role == "proof"
            ),
            TaskMediaRow,
            scope,
        )
        return (await self.s.execute(stmt.limit(1))).scalar() is not None

    async def first_admin_id(self) -> str | None:
        ids = await active_admin_ids(self.s)
        return ids[0] if ids else None

    async def assigned_views(
        self,
        scope: Scope,
        user_id: str,
        team_ids: Sequence[str],
        statuses: Sequence[str],
        done_since: datetime | None = None,
    ) -> list[TaskView]:
        mine = TaskRow.assigned_to_user_id == user_id
        if team_ids:
            mine = or_(mine, TaskRow.assigned_team_id.in_(list(team_ids)))
        wanted = TaskRow.status.in_(list(statuses))
        if done_since is not None:
            wanted = or_(wanted, and_(TaskRow.status == "done", TaskRow.completed_at >= done_since))
        # Masters carry the assignee too (they mirror the copy), but the job is
        # the copy: counting both showed every job twice and doubled earnings.
        not_master = ~TaskRow.list_id.in_(
            scoped(select(ListRow.id).where(ListRow.type == "master"), ListRow, scope)
        )
        stmt = live_tasks(scope).where(mine, wanted, not_master)
        rows = (await self.s.execute(stmt)).scalars().all()
        return await task_views(self.s, rows, self.clock)

    async def task_view(self, scope: Scope, task_id: str) -> TaskView | None:
        row = await get_task_row(self.s, scope, task_id)
        if row is None:
            return None
        return (await task_views(self.s, [row], self.clock))[0]

    async def insert_payment(self, scope: Scope, payment: NewPayment) -> str:
        row = PaymentRow(
            payer_id=payment.payer_id,
            payee_id=payment.payee_id,
            amount_cents=payment.amount_cents,
            method=payment.method,
            status=payment.status,
            external_note=payment.external_note,
            covers_task_ids=payment.covers_task_ids,
            paid_at=payment.paid_at,
            created_at=payment.created_at,
            tenant_id=scope.tenant_id,
            persona_id=scope.persona_id,
        )
        self.s.add(row)
        await self.s.flush()
        return row.id

    async def payments(self, scope: Scope, payee_id: str | None) -> list[PaymentRecord]:
        stmt = scoped(
            select(PaymentRow).where(PaymentRow.deleted_at.is_(None)), PaymentRow, scope
        ).order_by(PaymentRow.created_at.desc())
        if payee_id is not None:
            stmt = stmt.where(PaymentRow.payee_id == payee_id)
        rows = (await self.s.execute(stmt)).scalars().all()
        names = await user_names(self.s, [p for r in rows for p in (r.payer_id, r.payee_id)])
        return [
            PaymentRecord(
                id=r.id,
                payer_id=r.payer_id,
                payer_name=names.get(r.payer_id),
                payee_id=r.payee_id,
                payee_name=names.get(r.payee_id),
                amount_cents=r.amount_cents,
                method=r.method,
                status=r.status,
                external_note=r.external_note,
                covers_task_ids=list(r.covers_task_ids or []),
                paid_at=r.paid_at,
                created_at=r.created_at,
            )
            for r in rows
        ]
