"""SQL side of notifications: recipients, push subscriptions, badge counts."""

from __future__ import annotations

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.models import Scope
from ...domain.notify import BadgeCounts, PushSubscription, Recipient
from .base import scoped
from .tables import PushSubRow, TaskCommentRow, TaskRow, TeamMemberRow, TeamRow, UserRow


class SqlBadgeRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def _count(self, stmt) -> int:  # type: ignore[no-untyped-def]
        return int((await self.s.execute(stmt)).scalar() or 0)

    async def worker_counts(self, scope: Scope, user_id: str) -> BadgeCounts:
        my_teams = scoped(
            select(TeamMemberRow.team_id)
            .join(TeamRow, TeamRow.id == TeamMemberRow.team_id)
            .where(TeamMemberRow.user_id == user_id),
            TeamRow,
            scope,
        )
        mine = or_(TaskRow.assigned_to_user_id == user_id, TaskRow.assigned_team_id.in_(my_teams))
        new_jobs = await self._count(
            scoped(
                select(func.count(TaskRow.id)).where(
                    mine,
                    TaskRow.status == "assigned",
                    TaskRow.deleted_at.is_(None),
                    # The worker's copies, not the admin's master rows.
                    TaskRow.source_task_id.is_not(None),
                ),
                TaskRow,
                scope,
            )
        )
        my_tasks = scoped(
            select(TaskRow.id).where(mine, TaskRow.deleted_at.is_(None)), TaskRow, scope
        )
        unread = await self._count(
            scoped(
                select(func.count(TaskCommentRow.id)).where(
                    TaskCommentRow.task_id.in_(my_tasks),
                    TaskCommentRow.author_id != user_id,
                    TaskCommentRow.read_at.is_(None),
                ),
                TaskCommentRow,
                scope,
            )
        )
        return BadgeCounts.of(new_jobs, unread)

    async def admin_counts(self, scope: Scope) -> BadgeCounts:
        review = await self._count(
            scoped(
                select(func.count(TaskRow.id)).where(
                    TaskRow.status == "done",
                    TaskRow.deleted_at.is_(None),
                    TaskRow.source_task_id.is_(None),  # master rows only
                ),
                TaskRow,
                scope,
            )
        )
        unread = await self._count(
            scoped(
                select(func.count(TaskCommentRow.id))
                .join(UserRow, UserRow.id == TaskCommentRow.author_id)
                .where(UserRow.role != "admin", TaskCommentRow.read_at.is_(None)),
                TaskCommentRow,
                scope,
            )
        )
        return BadgeCounts.of(review, unread)


class SqlNotifyRepository(SqlBadgeRepository):
    async def recipient(self, user_id: str) -> Recipient | None:
        row = await self.s.get(UserRow, user_id)
        if row is None:
            return None
        return Recipient(
            id=row.id,
            email=row.email,
            phone=row.phone,
            notify_pref=row.notify_pref,  # type: ignore[arg-type]
            role=row.role,  # type: ignore[arg-type]
        )

    async def push_subscriptions(self, user_id: str) -> list[PushSubscription]:
        rows = await self.s.execute(
            select(PushSubRow).where(PushSubRow.user_id == user_id).order_by(PushSubRow.created_at)
        )
        return [
            PushSubscription(id=r.id, endpoint=r.endpoint, p256dh=r.keys_p256dh, auth=r.keys_auth)
            for r in rows.scalars()
        ]

    async def remove_push_subscription(self, sub_id: str) -> None:
        await self.s.execute(delete(PushSubRow).where(PushSubRow.id == sub_id))
        await self.s.flush()


class SqlPushRegistry:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def save(self, user_id: str, endpoint: str, p256dh: str, auth: str) -> None:
        row = (
            await self.s.execute(select(PushSubRow).where(PushSubRow.endpoint == endpoint))
        ).scalar()
        if row is None:
            self.s.add(
                PushSubRow(user_id=user_id, endpoint=endpoint, keys_p256dh=p256dh, keys_auth=auth)
            )
        else:
            # The same browser, maybe now signed in as someone else: it is theirs now.
            row.user_id = user_id
            row.keys_p256dh = p256dh
            row.keys_auth = auth
        await self.s.flush()

    async def remove(self, user_id: str, endpoint: str) -> None:
        await self.s.execute(
            delete(PushSubRow).where(PushSubRow.endpoint == endpoint, PushSubRow.user_id == user_id)
        )
        await self.s.flush()
