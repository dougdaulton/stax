"""SQL helpers every domain adapter shares: people, lists, the audit log."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.models import Principal, Scope
from .base import scoped
from .tables import AuditLogRow, ListRow, SettingRow, TeamMemberRow, TeamRow, UserRow

MASTER_LIST_NAME = "Master List"
PERSONAL_LIST_NAME = "My Jobs"


def principal_from_row(u: UserRow) -> Principal:
    return Principal(
        id=u.id,
        email=u.email,
        name=u.name,
        image=u.image,
        role=u.role,  # type: ignore[arg-type]
        phone=u.phone,
        payment_method=u.payment_method,  # type: ignore[arg-type]
        payment_handle=u.payment_handle,
        notify_pref=u.notify_pref,  # type: ignore[arg-type]
    )


async def get_principal(s: AsyncSession, user_id: str) -> Principal | None:
    row = await s.get(UserRow, user_id)
    return principal_from_row(row) if row else None


async def user_names(s: AsyncSession, ids: Iterable[str | None]) -> dict[str, str | None]:
    """id -> display name (name, else email) for the given people."""
    wanted = {i for i in ids if i}
    if not wanted:
        return {}
    rows = await s.execute(
        select(UserRow.id, UserRow.name, UserRow.email).where(UserRow.id.in_(wanted))
    )
    return {r.id: r.name or r.email for r in rows}


async def _ensure_list(s: AsyncSession, scope: Scope, owner_id: str, kind: str, name: str) -> str:
    stmt = scoped(
        select(ListRow.id).where(ListRow.owner_user_id == owner_id, ListRow.type == kind),
        ListRow,
        scope,
    ).limit(1)
    found = (await s.execute(stmt)).scalar()
    if found:
        return found
    row = ListRow(
        name=name,
        type=kind,
        owner_user_id=owner_id,
        tenant_id=scope.tenant_id,
        persona_id=scope.persona_id,
    )
    s.add(row)
    await s.flush()
    return row.id


async def ensure_master_list(s: AsyncSession, scope: Scope, owner_id: str) -> str:
    """The admin's master list (every task starts here)."""
    return await _ensure_list(s, scope, owner_id, "master", MASTER_LIST_NAME)


async def ensure_personal_list(s: AsyncSession, scope: Scope, user_id: str) -> str:
    """A worker's own list, which holds their copies of assigned tasks."""
    return await _ensure_list(s, scope, user_id, "personal", PERSONAL_LIST_NAME)


class SqlAuditLog:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def record(
        self,
        scope: Scope,
        action: str,
        entity: str,
        entity_id: str | None,
        meta: dict[str, Any] | None = None,
    ) -> None:
        self.s.add(
            AuditLogRow(
                actor_id=scope.user_id,
                action=action,
                entity=entity,
                entity_id=entity_id,
                meta=meta,
                tenant_id=scope.tenant_id,
                persona_id=scope.persona_id,
            )
        )
        await self.s.flush()


async def family_team_id(s: AsyncSession, scope: Scope) -> str | None:
    """The household's built-in Family circle, if it has been made yet."""
    stmt = scoped(select(TeamRow.id).where(TeamRow.is_family.is_(True)), TeamRow, scope)
    return (await s.execute(stmt.limit(1))).scalar()


async def is_family_member(s: AsyncSession, scope: Scope, user: Principal) -> bool:
    """Admins are always in the Family circle; others when they're on its team."""
    if user.is_admin:
        return True
    team_id = await family_team_id(s, scope)
    if team_id is None:
        return False
    found = await s.get(TeamMemberRow, (team_id, user.id))
    return found is not None


ANTHROPIC_KEY_SETTING = "anthropic_api_key"


async def assistant_configured(s: AsyncSession, env_key: str | None) -> bool:
    """A key from the environment, or one saved (encrypted) on the Settings page."""
    if env_key:
        return True
    row = await s.get(SettingRow, ANTHROPIC_KEY_SETTING)
    return bool(row and row.value)


async def ensure_team_list(s: AsyncSession, scope: Scope, team_id: str, team_name: str) -> str:
    """A team's shared list, made on first use."""
    stmt = scoped(
        select(ListRow.id).where(ListRow.type == "team", ListRow.team_id == team_id),
        ListRow,
        scope,
    )
    found = (await s.execute(stmt.limit(1))).scalar()
    if found:
        return found
    row = ListRow(
        name=team_name,
        type="team",
        team_id=team_id,
        tenant_id=scope.tenant_id,
        persona_id=scope.persona_id,
    )
    s.add(row)
    await s.flush()
    return row.id


async def ensure_family_team(s: AsyncSession, scope: Scope) -> tuple[str, str]:
    """The built-in Family circle and its list (both named "Family"), made lazily.

    Returns ``(team_id, list_id)``.
    """
    team_id = await family_team_id(s, scope)
    if team_id is None:
        team = TeamRow(
            name="Family", is_family=True, tenant_id=scope.tenant_id, persona_id=scope.persona_id
        )
        s.add(team)
        await s.flush()
        team_id = team.id
    return team_id, await ensure_team_list(s, scope, team_id, "Family")
