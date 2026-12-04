"""A task's comment thread."""

from __future__ import annotations

from fastapi import APIRouter, Query, status

from ..deps import CurrentUser, TenantScope
from ..schemas import ApiModel, Ok, Timestamp
from .crew_deps import Comments

router = APIRouter(prefix="/comments", tags=["crew"])


class CommentMediaOut(ApiModel):
    id: str
    url: str
    thumbnail_url: str | None
    kind: str


class CommentOut(ApiModel):
    id: str
    task_id: str
    author_id: str
    author_name: str
    body: str
    media: list[CommentMediaOut]
    read_at: Timestamp | None
    created_at: Timestamp
    mine: bool


class CommentIn(ApiModel):
    task_id: str = ""
    body: str = ""
    media_ids: list[str] | None = None


class CommentCreated(ApiModel):
    id: str


class ReadIn(ApiModel):
    task_id: str = ""


@router.get("", response_model=list[CommentOut])
async def thread(
    user: CurrentUser,
    scope: TenantScope,
    comments: Comments,
    task_id: str = Query(alias="taskId"),
):
    """Oldest first, attachments resolved. 404 for a task the caller can't see."""
    return [CommentOut.model_validate(c) for c in await comments.thread(scope, user, task_id)]


@router.post("", response_model=CommentCreated, status_code=status.HTTP_201_CREATED)
async def add_comment(body: CommentIn, user: CurrentUser, scope: TenantScope, comments: Comments):
    comment_id = await comments.add(scope, user, body.task_id, body.body, body.media_ids)
    return CommentCreated(id=comment_id)


@router.post("/read", response_model=Ok)
async def mark_read(body: ReadIn, user: CurrentUser, scope: TenantScope, comments: Comments):
    """Mark everyone else's comments on the task read."""
    await comments.mark_read(scope, user, body.task_id)
    return Ok()
