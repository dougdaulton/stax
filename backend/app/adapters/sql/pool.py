"""SQL side of the Pool: pool tasks and claims."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.clock import Clock
from ...domain.models import Scope
from ...domain.pool import ClaimRecord, ClaimTask, ClaimView
from ...domain.task_view import TaskView
from .base import scoped
from .crew import active_admin_ids, live_tasks
from .tables import PoolClaimRow, TaskRow, UserRow
from .task_views import task_views


def _on_board(scope: Scope) -> Any:
    return live_tasks(scope).where(
        TaskRow.kind == "pool",
        TaskRow.status == "backlog",
        TaskRow.assigned_to_user_id.is_(None),
        TaskRow.assigned_team_id.is_(None),
    )


class SqlPoolRepository:
    def __init__(self, session: AsyncSession, clock: Clock) -> None:
        self.s = session
        self.clock = clock

    async def pool_views(self, scope: Scope) -> list[TaskView]:
        stmt = _on_board(scope).order_by(
            TaskRow.due_date.asc().nulls_last(),
            TaskRow.value_cents.desc().nulls_last(),
            TaskRow.created_at.desc(),
        )
        rows = (await self.s.execute(stmt)).scalars().all()
        return await task_views(self.s, rows, self.clock)

    async def claimable(self, scope: Scope, task_ids: Sequence[str]) -> list[ClaimTask]:
        if not task_ids:
            return []
        rows = (
            (await self.s.execute(_on_board(scope).where(TaskRow.id.in_(list(task_ids)))))
            .scalars()
            .all()
        )
        # Keep the claim's own order, so the summary reads the way it was asked.
        by_id = {r.id: ClaimTask(r.id, r.title, r.value_cents) for r in rows}
        return [by_id[i] for i in task_ids if i in by_id]

    async def held_task_ids(self, scope: Scope) -> set[str]:
        stmt = scoped(
            select(PoolClaimRow.task_ids).where(PoolClaimRow.status == "pending"),
            PoolClaimRow,
            scope,
        )
        return {tid for ids in (await self.s.execute(stmt)).scalars() for tid in ids or []}

    async def has_pending_claim(self, scope: Scope, user_id: str) -> bool:
        stmt = scoped(
            select(PoolClaimRow.id).where(
                PoolClaimRow.claimer_user_id == user_id, PoolClaimRow.status == "pending"
            ),
            PoolClaimRow,
            scope,
        )
        return (await self.s.execute(stmt.limit(1))).scalar() is not None

    async def insert_claim(
        self, scope: Scope, claimer_id: str, task_ids: list[str], message: str | None, at: datetime
    ) -> str:
        row = PoolClaimRow(
            claimer_user_id=claimer_id,
            task_ids=task_ids,
            message=message,
            status="pending",
            created_at=at,
            tenant_id=scope.tenant_id,
            persona_id=scope.persona_id,
        )
        self.s.add(row)
        await self.s.flush()
        return row.id

    async def get_claim(self, scope: Scope, claim_id: str) -> ClaimRecord | None:
        stmt = scoped(select(PoolClaimRow).where(PoolClaimRow.id == claim_id), PoolClaimRow, scope)
        row = (await self.s.execute(stmt)).scalar()
        if row is None:
            return None
        return ClaimRecord(
            id=row.id,
            claimer_user_id=row.claimer_user_id,
            task_ids=list(row.task_ids or []),
            message=row.message,
            status=row.status,
        )

    async def update_claim(self, scope: Scope, claim_id: str, **values: Any) -> None:
        await self.s.execute(
            update(PoolClaimRow)
            .where(
                PoolClaimRow.id == claim_id,
                PoolClaimRow.tenant_id == scope.tenant_id,
                PoolClaimRow.persona_id == scope.persona_id,
            )
            .values(**values)
        )

    async def claim_views(
        self, scope: Scope, *, claimer_id: str | None = None, status: str | None = None
    ) -> list[ClaimView]:
        stmt = scoped(select(PoolClaimRow), PoolClaimRow, scope)
        if claimer_id is not None:
            stmt = stmt.where(PoolClaimRow.claimer_user_id == claimer_id).order_by(
                PoolClaimRow.created_at.desc()
            )
        else:
            stmt = stmt.order_by(PoolClaimRow.created_at.asc())
        if status is not None:
            stmt = stmt.where(PoolClaimRow.status == status)
        rows = (await self.s.execute(stmt)).scalars().all()
        if not rows:
            return []

        all_ids = list({tid for r in rows for tid in r.task_ids or []})
        tasks: dict[str, ClaimTask] = {}
        if all_ids:
            found = await self.s.execute(
                scoped(
                    select(TaskRow.id, TaskRow.title, TaskRow.value_cents).where(
                        TaskRow.id.in_(all_ids)
                    ),
                    TaskRow,
                    scope,
                )
            )
            tasks = {t.id: ClaimTask(t.id, t.title, t.value_cents) for t in found}
        names = await self._first_names(r.claimer_user_id for r in rows)
        out: list[ClaimView] = []
        for r in rows:
            claim_tasks = [tasks[i] for i in r.task_ids or [] if i in tasks]
            out.append(
                ClaimView(
                    id=r.id,
                    claimer_user_id=r.claimer_user_id,
                    claimer_name=names.get(r.claimer_user_id),
                    message=r.message,
                    status=r.status,
                    response_message=r.response_message,
                    created_at=r.created_at,
                    tasks=claim_tasks,
                    total_cents=sum(t.value_cents or 0 for t in claim_tasks),
                )
            )
        return out

    async def _first_names(self, ids: Any) -> dict[str, str | None]:
        # The screens showed the claimer's name only (no email fallback).
        wanted = list(set(ids))
        rows = await self.s.execute(select(UserRow.id, UserRow.name).where(UserRow.id.in_(wanted)))
        return {r.id: r.name for r in rows}

    async def admin_ids(self) -> list[str]:
        return await active_admin_ids(self.s)
