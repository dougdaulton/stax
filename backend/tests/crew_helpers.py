"""Setup helpers for the crew tests: tasks, teams and media straight into the database."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import select

from app.adapters.sql.common import ensure_master_list
from app.adapters.sql.tables import (
    AuditLogRow,
    TaskMediaRow,
    TaskRow,
    TeamMemberRow,
    TeamRow,
)
from app.domain.models import Scope

from .conftest import PERSONA, TENANT, tx


def scope_for(user_id: str, tenant: str = TENANT) -> Scope:
    return Scope(user_id=user_id, tenant_id=tenant, persona_id=PERSONA)


async def make_task(
    app, owner: str, title: str = "Mow lawn", *, list_id: str | None = None, **cols: Any
) -> str:
    """A task on the owner's master list (or ``list_id``)."""
    tenant = cols.pop("tenant_id", TENANT)
    async with tx(app) as s:
        lid = list_id or await ensure_master_list(s, scope_for(owner, tenant), owner)
        now = app.state.container.clock.now()
        row = TaskRow(
            list_id=lid,
            title=title,
            created_by=owner,
            tenant_id=tenant,
            persona_id=PERSONA,
            photo_urls=[],
            created_at=cols.pop("created_at", now - timedelta(days=1)),
            updated_at=now,
            **cols,
        )
        s.add(row)
        await s.flush()
        return row.id


async def make_team(app, name: str, members: list[str], *, is_family: bool = False) -> str:
    async with tx(app) as s:
        team = TeamRow(name=name, is_family=is_family, tenant_id=TENANT, persona_id=PERSONA)
        s.add(team)
        await s.flush()
        for uid in members:
            s.add(TeamMemberRow(team_id=team.id, user_id=uid))
        return team.id


async def add_media_row(app, task_id: str, uploader: str, role: str = "proof", **cols) -> str:
    async with tx(app) as s:
        row = TaskMediaRow(
            task_id=task_id,
            uploader_id=uploader,
            kind=cols.pop("kind", "photo"),
            role=role,
            url=cols.pop("url", "/api/media/x"),
            tenant_id=TENANT,
            persona_id=PERSONA,
            **cols,
        )
        s.add(row)
        await s.flush()
        return row.id


async def task_row(app, task_id: str) -> TaskRow:
    async with tx(app) as s:
        row = await s.get(TaskRow, task_id)
        assert row is not None
        return row


async def update_task(app, task_id: str, **values: Any) -> None:
    async with tx(app) as s:
        row = await s.get(TaskRow, task_id)
        for k, v in values.items():
            setattr(row, k, v)


async def tasks_where(app, *conds) -> list[TaskRow]:
    async with tx(app) as s:
        return list((await s.execute(select(TaskRow).where(*conds))).scalars())


async def audit_actions(app) -> list[str]:
    async with tx(app) as s:
        rows = await s.execute(select(AuditLogRow.action).order_by(AuditLogRow.created_at))
        return list(rows.scalars())


def sent(app) -> list[dict]:
    return app.state.container.notifier.sent


def clear_sent(app) -> None:
    app.state.container.notifier.sent.clear()
