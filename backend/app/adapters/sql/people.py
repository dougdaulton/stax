"""SQL side of the roster: people, teams, memberships, invites."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import delete, func, nulls_last, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.models import Principal, Role, Scope
from ...domain.people import (
    AssigneeTeam,
    InviteRecord,
    NewInvite,
    Person,
    PersonRef,
    TeamMember,
    TeamWithMembers,
)
from .base import scoped
from .common import get_principal
from .tables import (
    InviteRow,
    ListRow,
    TaskRow,
    TeamMemberRow,
    TeamRow,
    UserRow,
    WorkBlockRow,
)

# Postgres sorts NULL names last by default and SQLite first; pin the old order.
BY_NAME = nulls_last(UserRow.name.asc())


def _aware(at: datetime | None) -> datetime | None:
    # SQLite hands back naive datetimes; they were written as UTC.
    if at is None or at.tzinfo is not None:
        return at
    return at.replace(tzinfo=UTC)


def _invite(row: InviteRow) -> InviteRecord:
    return InviteRecord(
        id=row.id,
        name=row.name,
        email=row.email,
        phone=row.phone,
        role=row.role,  # type: ignore[arg-type]
        token=row.token,
        created_at=_aware(row.created_at),  # type: ignore[arg-type]
        expires_at=_aware(row.expires_at),  # type: ignore[arg-type]
        accepted_at=_aware(row.accepted_at),
    )


def _member(r) -> TeamMember:  # type: ignore[no-untyped-def]
    return TeamMember(id=r.id, name=r.name, email=r.email)


class SqlPeopleRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    # ---- people

    async def list_people(self) -> list[Person]:
        rows = await self.s.execute(
            select(UserRow).where(UserRow.deactivated_at.is_(None)).order_by(BY_NAME, UserRow.id)
        )
        return [
            Person(
                id=u.id,
                name=u.name,
                email=u.email,
                phone=u.phone,
                payment_method=u.payment_method,  # type: ignore[arg-type]
                role=u.role,  # type: ignore[arg-type]
                # Joined = has signed in at least once (sign-in sets email_verified).
                pending=u.email_verified is None,
            )
            for u in rows.scalars()
        ]

    async def get_person(self, user_id: str) -> PersonRef | None:
        row = await self.s.get(UserRow, user_id)
        if row is None:
            return None
        return PersonRef(id=row.id, role=row.role, email=row.email)  # type: ignore[arg-type]

    async def email_owner(self, email: str) -> str | None:
        return (
            await self.s.execute(
                select(UserRow.id).where(func.lower(UserRow.email) == email.lower()).limit(1)
            )
        ).scalar()

    async def add_person(self, name: str, email: str | None) -> str:
        row = UserRow(name=name, email=email, role="member")
        self.s.add(row)
        await self.s.flush()
        return row.id

    async def deactivate(self, user_id: str, at: datetime) -> None:
        await self.s.execute(update(UserRow).where(UserRow.id == user_id).values(deactivated_at=at))

    async def set_role(self, user_id: str, role: Role) -> None:
        await self.s.execute(update(UserRow).where(UserRow.id == user_id).values(role=role))

    async def set_email(self, user_id: str, email: str) -> None:
        await self.s.execute(update(UserRow).where(UserRow.id == user_id).values(email=email))

    async def other_active_admin(self, user_id: str) -> bool:
        found = await self.s.execute(
            select(UserRow.id)
            .where(
                UserRow.role == "admin",
                UserRow.id != user_id,
                UserRow.deactivated_at.is_(None),
            )
            .limit(1)
        )
        return found.scalar() is not None

    async def active_people(self) -> list[TeamMember]:
        rows = await self.s.execute(
            select(UserRow.id, UserRow.name, UserRow.email)
            .where(UserRow.deactivated_at.is_(None))
            .order_by(BY_NAME, UserRow.id)
        )
        return [_member(r) for r in rows]

    async def principal(self, user_id: str) -> Principal | None:
        return await get_principal(self.s, user_id)

    # ---- teams

    async def list_teams(self, scope: Scope) -> list[TeamWithMembers]:
        teams = (
            await self.s.execute(
                scoped(select(TeamRow.id, TeamRow.name), TeamRow, scope).order_by(
                    TeamRow.name, TeamRow.id
                )
            )
        ).all()
        if not teams:
            return []
        members: dict[str, list[TeamMember]] = {}
        rows = await self.s.execute(
            select(TeamMemberRow.team_id, UserRow.id, UserRow.name, UserRow.email)
            .join(UserRow, UserRow.id == TeamMemberRow.user_id)
            .where(TeamMemberRow.team_id.in_([t.id for t in teams]))
            .order_by(BY_NAME, UserRow.id)
        )
        for r in rows:
            members.setdefault(r.team_id, []).append(_member(r))
        return [TeamWithMembers(id=t.id, name=t.name, members=members.get(t.id, [])) for t in teams]

    async def team_name(self, scope: Scope, team_id: str) -> str | None:
        return (
            await self.s.execute(
                scoped(select(TeamRow.name).where(TeamRow.id == team_id), TeamRow, scope)
            )
        ).scalar()

    async def create_team(self, scope: Scope, name: str) -> str:
        row = TeamRow(name=name, tenant_id=scope.tenant_id, persona_id=scope.persona_id)
        self.s.add(row)
        await self.s.flush()
        return row.id

    async def delete_team(self, scope: Scope, team_id: str) -> None:
        # Postgres cascades these; SQLite (development) doesn't enforce foreign keys,
        # so remove the memberships and the team's list explicitly. The list's tasks
        # go with it by ON DELETE CASCADE.
        await self.s.execute(delete(TeamMemberRow).where(TeamMemberRow.team_id == team_id))
        await self.s.execute(
            delete(ListRow).where(
                ListRow.team_id == team_id,
                ListRow.tenant_id == scope.tenant_id,
                ListRow.persona_id == scope.persona_id,
            )
        )
        await self.s.execute(
            delete(TeamRow).where(
                TeamRow.id == team_id,
                TeamRow.tenant_id == scope.tenant_id,
                TeamRow.persona_id == scope.persona_id,
            )
        )
        await self.s.flush()

    async def team_has_live_tasks(self, scope: Scope, team_id: str) -> bool:
        found = await self.s.execute(
            scoped(
                select(TaskRow.id).where(
                    TaskRow.assigned_team_id == team_id,
                    TaskRow.deleted_at.is_(None),
                    TaskRow.status != "paid",
                ),
                TaskRow,
                scope,
            ).limit(1)
        )
        return found.scalar() is not None

    async def team_has_history(self, scope: Scope, team_id: str) -> bool:
        own_lists = select(ListRow.id).where(ListRow.team_id == team_id)
        task = await self.s.execute(
            scoped(
                select(TaskRow.id).where(
                    TaskRow.assigned_team_id == team_id, TaskRow.list_id.not_in(own_lists)
                ),
                TaskRow,
                scope,
            ).limit(1)
        )
        if task.scalar() is not None:
            return True
        block = await self.s.execute(
            scoped(
                select(WorkBlockRow.id).where(WorkBlockRow.assignee_team_id == team_id),
                WorkBlockRow,
                scope,
            ).limit(1)
        )
        return block.scalar() is not None

    async def add_member(self, team_id: str, user_id: str) -> None:
        if await self.s.get(TeamMemberRow, (team_id, user_id)) is None:
            self.s.add(TeamMemberRow(team_id=team_id, user_id=user_id))
            await self.s.flush()

    async def remove_member(self, team_id: str, user_id: str) -> None:
        await self.s.execute(
            delete(TeamMemberRow).where(
                TeamMemberRow.team_id == team_id, TeamMemberRow.user_id == user_id
            )
        )

    async def team_members(self, scope: Scope, team_id: str) -> list[TeamMember]:
        return await self.active_members_of([team_id])

    async def active_members_of(self, team_ids: list[str]) -> list[TeamMember]:
        rows = await self.s.execute(
            select(UserRow.id, UserRow.name, UserRow.email)
            .join(TeamMemberRow, TeamMemberRow.user_id == UserRow.id)
            .where(TeamMemberRow.team_id.in_(team_ids), UserRow.deactivated_at.is_(None))
            .order_by(BY_NAME, UserRow.id)
        )
        return [_member(r) for r in rows]

    async def teams_of(self, scope: Scope, user_id: str) -> list[AssigneeTeam]:
        rows = await self.s.execute(
            scoped(
                select(TeamRow.id, TeamRow.name)
                .join(TeamMemberRow, TeamMemberRow.team_id == TeamRow.id)
                .where(TeamMemberRow.user_id == user_id),
                TeamRow,
                scope,
            ).order_by(TeamRow.name, TeamRow.id)
        )
        return [AssigneeTeam(id=r.id, name=r.name, member_count=0) for r in rows]

    async def all_teams_with_counts(self, scope: Scope) -> list[AssigneeTeam]:
        counts = (
            select(TeamMemberRow.team_id, func.count().label("n"))
            .group_by(TeamMemberRow.team_id)
            .subquery()
        )
        rows = await self.s.execute(
            scoped(
                select(TeamRow.id, TeamRow.name, func.coalesce(counts.c.n, 0).label("n")).outerjoin(
                    counts, counts.c.team_id == TeamRow.id
                ),
                TeamRow,
                scope,
            ).order_by(TeamRow.name, TeamRow.id)
        )
        return [AssigneeTeam(id=r.id, name=r.name, member_count=int(r.n)) for r in rows]

    # ---- invites

    async def create_invite(self, scope: Scope, invite: NewInvite) -> InviteRecord:
        row = InviteRow(
            name=invite.name,
            email=invite.email,
            phone=invite.phone,
            payment_method=invite.payment_method,
            payment_handle=invite.payment_handle,
            token=invite.token,
            role=invite.role,
            invited_by=invite.invited_by,
            expires_at=invite.expires_at,
            tenant_id=scope.tenant_id,
            persona_id=scope.persona_id,
        )
        self.s.add(row)
        await self.s.flush()
        await self.s.refresh(row)
        return _invite(row)

    async def list_invites(self, scope: Scope) -> list[InviteRecord]:
        rows = await self.s.execute(
            scoped(select(InviteRow), InviteRow, scope).order_by(
                InviteRow.created_at.desc(), InviteRow.id
            )
        )
        return [_invite(r) for r in rows.scalars()]

    async def get_invite(self, scope: Scope, invite_id: str) -> InviteRecord | None:
        row = (
            await self.s.execute(
                scoped(select(InviteRow).where(InviteRow.id == invite_id), InviteRow, scope)
            )
        ).scalar()
        return _invite(row) if row else None

    async def delete_invite(self, scope: Scope, invite_id: str) -> None:
        await self.s.execute(
            delete(InviteRow).where(
                InviteRow.id == invite_id,
                InviteRow.tenant_id == scope.tenant_id,
                InviteRow.persona_id == scope.persona_id,
            )
        )
        await self.s.flush()
