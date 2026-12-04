"""SQL side of task comments and task media rows."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.comments import CommentRecord, MediaBrief, TaskBrief
from ...domain.media import MediaRecord
from ...domain.models import Scope
from .base import scoped
from .crew import SqlTaskAccess, get_task_row
from .tables import TaskCommentRow, TaskMediaRow, UserRow


def _media_record(r: TaskMediaRow) -> MediaRecord:
    return MediaRecord(
        id=r.id,
        task_id=r.task_id,
        uploader_id=r.uploader_id,
        kind=r.kind,
        role=r.role,
        has_thumbnail=bool(r.thumbnail_url),
        caption=r.caption,
        size_bytes=r.size_bytes,
        created_at=r.created_at,
    )


class SqlMediaRepository(SqlTaskAccess):
    async def insert_media(
        self,
        scope: Scope,
        *,
        media_id: str,
        task_id: str,
        uploader_id: str,
        kind: str,
        role: str,
        has_thumbnail: bool,
        caption: str | None,
        size_bytes: int,
        at: datetime,
    ) -> None:
        self.s.add(
            TaskMediaRow(
                id=media_id,
                task_id=task_id,
                uploader_id=uploader_id,
                kind=kind,
                role=role,
                url=f"/api/v1/media/{media_id}",
                thumbnail_url=f"/api/v1/media/{media_id}?thumb=1" if has_thumbnail else None,
                caption=caption,
                size_bytes=size_bytes,
                duration_seconds=None,
                created_at=at,
                tenant_id=scope.tenant_id,
                persona_id=scope.persona_id,
            )
        )
        await self.s.flush()

    async def get_media(self, scope: Scope, media_id: str) -> MediaRecord | None:
        stmt = scoped(select(TaskMediaRow).where(TaskMediaRow.id == media_id), TaskMediaRow, scope)
        row = (await self.s.execute(stmt)).scalar()
        return _media_record(row) if row else None

    async def media_for_task(self, scope: Scope, task_id: str) -> list[MediaRecord]:
        stmt = scoped(
            select(TaskMediaRow).where(TaskMediaRow.task_id == task_id), TaskMediaRow, scope
        ).order_by(TaskMediaRow.created_at.asc())
        return [_media_record(r) for r in (await self.s.execute(stmt)).scalars()]

    async def delete_media(self, scope: Scope, media_id: str) -> None:
        await self.s.execute(
            delete(TaskMediaRow).where(
                TaskMediaRow.id == media_id,
                TaskMediaRow.tenant_id == scope.tenant_id,
                TaskMediaRow.persona_id == scope.persona_id,
            )
        )


class SqlCommentRepository(SqlTaskAccess):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def comments(self, scope: Scope, task_id: str) -> list[CommentRecord]:
        stmt = scoped(
            select(TaskCommentRow, UserRow.name)
            .join(UserRow, UserRow.id == TaskCommentRow.author_id)
            .where(TaskCommentRow.task_id == task_id),
            TaskCommentRow,
            scope,
        ).order_by(TaskCommentRow.created_at.asc())
        return [
            CommentRecord(
                id=c.id,
                task_id=c.task_id,
                author_id=c.author_id,
                author_name=name,
                body=c.body,
                media_ids=list(c.media_ids or []),
                read_at=c.read_at,
                created_at=c.created_at,
            )
            for c, name in (await self.s.execute(stmt)).all()
        ]

    async def media_briefs(self, scope: Scope, media_ids: Sequence[str]) -> list[MediaBrief]:
        stmt = scoped(
            select(TaskMediaRow).where(TaskMediaRow.id.in_(list(media_ids))),
            TaskMediaRow,
            scope,
        )
        return [
            MediaBrief(r.id, r.task_id, r.kind, bool(r.thumbnail_url))
            for r in (await self.s.execute(stmt)).scalars()
        ]

    async def own_media_count(
        self, scope: Scope, media_ids: Sequence[str], task_id: str, uploader_id: str
    ) -> int:
        stmt = scoped(
            select(func.count(TaskMediaRow.id)).where(
                TaskMediaRow.id.in_(list(media_ids)),
                TaskMediaRow.task_id == task_id,
                TaskMediaRow.uploader_id == uploader_id,
            ),
            TaskMediaRow,
            scope,
        )
        return int((await self.s.execute(stmt)).scalar() or 0)

    async def insert_comment(
        self,
        scope: Scope,
        *,
        task_id: str,
        author_id: str,
        body: str,
        media_ids: list[str],
        at: datetime,
    ) -> str:
        row = TaskCommentRow(
            task_id=task_id,
            author_id=author_id,
            body=body,
            media_ids=media_ids,
            created_at=at,
            tenant_id=scope.tenant_id,
            persona_id=scope.persona_id,
        )
        self.s.add(row)
        await self.s.flush()
        return row.id

    async def mark_read(self, scope: Scope, task_id: str, reader_id: str, at: datetime) -> None:
        await self.s.execute(
            update(TaskCommentRow)
            .where(
                TaskCommentRow.task_id == task_id,
                TaskCommentRow.author_id != reader_id,
                TaskCommentRow.read_at.is_(None),
                TaskCommentRow.tenant_id == scope.tenant_id,
                TaskCommentRow.persona_id == scope.persona_id,
            )
            .values(read_at=at)
        )

    async def task_brief(self, scope: Scope, task_id: str) -> TaskBrief | None:
        row = await get_task_row(self.s, scope, task_id)
        if row is None:
            return None
        return TaskBrief(row.id, row.title, row.assigned_to_user_id, row.source_task_id)

    async def any_admin_id(self) -> str | None:
        stmt = select(UserRow.id).where(UserRow.role == "admin").order_by(UserRow.created_at)
        return (await self.s.execute(stmt.limit(1))).scalar()
