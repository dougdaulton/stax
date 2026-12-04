"""The conversation on a task between the admin and whoever does the work.

Ported from ``lib/comments.ts`` and ``tasks/comment-actions.ts``. Anyone who
may see the task (``crew.can_access_task``) reads and posts. Attachments must
be media the author uploaded to this same task. Opening the thread marks the
other people's comments read. A new comment pings the other side: a worker's
goes to the admin (linking the master task), anyone else's to the assignee.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Protocol

from .clock import Clock
from .crew import TaskAccessRepository, can_access_task
from .errors import NotFound, ValidationFailed
from .media import media_url, thumb_url
from .models import Principal, Scope
from .ports import AuditLog, Notifier

MAX_COMMENT: Final = 2000
MAX_ATTACHMENTS: Final = 20
PREVIEW: Final = 80


@dataclass(frozen=True)
class CommentMedia:
    id: str
    url: str
    thumbnail_url: str | None
    kind: str


@dataclass(frozen=True)
class CommentRecord:
    id: str
    task_id: str
    author_id: str
    author_name: str | None
    body: str
    media_ids: list[str]
    read_at: datetime | None
    created_at: datetime


@dataclass(frozen=True)
class MediaBrief:
    id: str
    task_id: str
    kind: str
    has_thumbnail: bool


@dataclass(frozen=True)
class CommentView:
    id: str
    task_id: str
    author_id: str
    author_name: str
    body: str
    media: list[CommentMedia]
    read_at: datetime | None
    created_at: datetime
    mine: bool


@dataclass(frozen=True)
class TaskBrief:
    id: str
    title: str
    assigned_to_user_id: str | None
    source_task_id: str | None


class CommentRepository(TaskAccessRepository, Protocol):
    async def comments(self, scope: Scope, task_id: str) -> list[CommentRecord]:
        """Oldest first, with the author's name."""
        ...

    async def media_briefs(self, scope: Scope, media_ids: Sequence[str]) -> list[MediaBrief]: ...

    async def own_media_count(
        self, scope: Scope, media_ids: Sequence[str], task_id: str, uploader_id: str
    ) -> int:
        """How many of these ids are media on ``task_id`` uploaded by ``uploader_id``."""
        ...

    async def insert_comment(
        self,
        scope: Scope,
        *,
        task_id: str,
        author_id: str,
        body: str,
        media_ids: list[str],
        at: datetime,
    ) -> str: ...

    async def mark_read(self, scope: Scope, task_id: str, reader_id: str, at: datetime) -> None:
        """Set read_at on unread comments on the task written by anyone else."""
        ...

    async def task_brief(self, scope: Scope, task_id: str) -> TaskBrief | None: ...

    async def any_admin_id(self) -> str | None: ...


@dataclass
class CommentService:
    repo: CommentRepository
    clock: Clock
    audit: AuditLog
    notifier: Notifier

    async def thread(self, scope: Scope, user: Principal, task_id: str) -> list[CommentView]:
        if not await can_access_task(self.repo, scope, user, task_id):
            raise NotFound("Task not found", key="stax.error.task_not_found")
        rows = await self.repo.comments(scope, task_id)
        wanted = list({m for r in rows for m in r.media_ids})
        media: dict[str, CommentMedia] = {}
        for m in await self.repo.media_briefs(scope, wanted) if wanted else []:
            if m.task_id != task_id:
                continue  # never show another task's media through a comment
            media[m.id] = CommentMedia(
                m.id, media_url(m.id), thumb_url(m.id) if m.has_thumbnail else None, m.kind
            )
        return [
            CommentView(
                id=r.id,
                task_id=r.task_id,
                author_id=r.author_id,
                author_name=r.author_name or "Unknown",
                body=r.body,
                media=[media[i] for i in r.media_ids if i in media],
                read_at=r.read_at,
                created_at=r.created_at,
                mine=r.author_id == user.id,
            )
            for r in rows
        ]

    async def add(
        self,
        scope: Scope,
        user: Principal,
        task_id: str,
        body: str,
        media_ids: Sequence[str] | None = None,
    ) -> str:
        if not task_id:
            raise ValidationFailed("Missing task id", key="stax.error.missing_task_id")
        text = (body or "").strip()
        if not text:
            raise ValidationFailed("Comment cannot be empty", key="stax.error.comment_empty")
        if len(text) > MAX_COMMENT:
            raise ValidationFailed(
                "Comment is too long (max 2000 characters)", key="stax.error.comment_too_long"
            )
        ids = list(media_ids or [])
        if len(ids) > MAX_ATTACHMENTS or any(not i for i in ids):
            raise ValidationFailed("Invalid attachments", key="stax.error.attachments_invalid")
        if not await can_access_task(self.repo, scope, user, task_id):
            raise NotFound("Task not found", key="stax.error.task_not_found")
        wanted = list(dict.fromkeys(ids))
        if wanted and await self.repo.own_media_count(scope, wanted, task_id, user.id) != len(
            wanted
        ):
            raise ValidationFailed("Invalid attachments", key="stax.error.attachments_invalid")

        comment_id = await self.repo.insert_comment(
            scope,
            task_id=task_id,
            author_id=user.id,
            body=text,
            media_ids=wanted,
            at=self.clock.now(),
        )
        await self.audit.record(
            scope,
            "comment.added",
            "comment",
            comment_id,
            {"taskId": task_id, "mediaCount": len(wanted)},
        )

        task = await self.repo.task_brief(scope, task_id)
        if task is not None:
            if task.assigned_to_user_id == user.id:
                recipient = await self.repo.any_admin_id()
                url = f"/tasks/{task.source_task_id or task.id}"
            else:
                recipient = task.assigned_to_user_id
                url = f"/jobs/{task.id}"
            if recipient and recipient != user.id:
                preview = f"{text[:77]}..." if len(text) > PREVIEW else text
                await self.notifier.notify(
                    scope, recipient, title=f"💬 {task.title}", body=preview, url=url
                )
        return comment_id

    async def mark_read(self, scope: Scope, user: Principal, task_id: str) -> None:
        """A no-op for someone who can't see the task (as before)."""
        if not task_id:
            raise ValidationFailed("Missing task id", key="stax.error.missing_task_id")
        if not await can_access_task(self.repo, scope, user, task_id):
            return
        await self.repo.mark_read(scope, task_id, user.id, self.clock.now())
