"""Turn task rows into ``TaskView``s: tags and assignee names in two queries."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.clock import Clock
from ...domain.task_view import Tag, TaskView, build_task_view
from .tables import TagRow, TaskRow, TaskTagRow, TeamRow, UserRow


async def tags_by_task(s: AsyncSession, task_ids: Sequence[str]) -> dict[str, list[Tag]]:
    out: dict[str, list[Tag]] = {}
    if not task_ids:
        return out
    rows = await s.execute(
        select(TaskTagRow.task_id, TagRow.id, TagRow.name, TagRow.color)
        .join(TagRow, TagRow.id == TaskTagRow.tag_id)
        .where(TaskTagRow.task_id.in_(list(task_ids)))
        .order_by(TagRow.name)
    )
    for r in rows:
        out.setdefault(r.task_id, []).append(Tag(id=r.id, name=r.name, color=r.color))
    return out


async def assignee_names(s: AsyncSession, rows: Sequence[TaskRow]) -> dict[str, str | None]:
    """task id -> the assigned person's name, else the assigned team's name."""
    user_ids = {r.assigned_to_user_id for r in rows if r.assigned_to_user_id}
    team_ids = {r.assigned_team_id for r in rows if r.assigned_team_id}
    people: dict[str, str | None] = {}
    teams: dict[str, str] = {}
    if user_ids:
        for u in await s.execute(
            select(UserRow.id, UserRow.name, UserRow.email).where(UserRow.id.in_(user_ids))
        ):
            people[u.id] = u.name or u.email
    if team_ids:
        for t in await s.execute(select(TeamRow.id, TeamRow.name).where(TeamRow.id.in_(team_ids))):
            teams[t.id] = t.name
    out: dict[str, str | None] = {}
    for r in rows:
        if r.assigned_to_user_id:
            out[r.id] = people.get(r.assigned_to_user_id)
        elif r.assigned_team_id:
            out[r.id] = teams.get(r.assigned_team_id)
        else:
            out[r.id] = None
    return out


async def task_views(s: AsyncSession, rows: Sequence[TaskRow], clock: Clock) -> list[TaskView]:
    ids = [r.id for r in rows]
    tags = await tags_by_task(s, ids)
    names = await assignee_names(s, rows)
    now, today = clock.now(), clock.today()
    return [
        build_task_view(
            r, tags=tags.get(r.id, []), assignee_name=names.get(r.id), now=now, today=today
        )
        for r in rows
    ]
