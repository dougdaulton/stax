"""SQL side of sign-in: people by email, invites, acceptance."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.access import AccountRecord, PendingInvite, audit_scope
from ...domain.models import Principal, Role
from .common import SqlAuditLog, get_principal, principal_from_row
from .tables import InviteRow, UserRow


def _pending(row: InviteRow) -> PendingInvite:
    return PendingInvite(
        id=row.id,
        email=row.email,
        name=row.name,
        phone=row.phone,
        role=row.role,  # type: ignore[arg-type]
        payment_method=row.payment_method,
        payment_handle=row.payment_handle,
        tenant_id=row.tenant_id,
        persona_id=row.persona_id,
    )


class SqlAccessRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def find_by_email(self, email: str) -> AccountRecord | None:
        row = (
            await self.s.execute(
                select(UserRow).where(func.lower(UserRow.email) == email.lower()).limit(1)
            )
        ).scalar()
        if row is None:
            return None
        return AccountRecord(
            principal=principal_from_row(row),
            deactivated=row.deactivated_at is not None,
            verified=row.email_verified is not None,
        )

    async def create(self, *, email: str, name: str | None, image: str | None, role: Role) -> str:
        row = UserRow(email=email, name=name, image=image, role=role)
        self.s.add(row)
        await self.s.flush()
        return row.id

    async def mark_signed_in(
        self, user_id: str, *, at: datetime, name: str | None, image: str | None
    ) -> None:
        row = await self.s.get(UserRow, user_id)
        if row is None:
            return
        if row.email_verified is None:
            row.email_verified = at
        if name and not row.name:
            row.name = name
        if image and not row.image:
            row.image = image
        await self.s.flush()

    async def pending_invite_by_token(self, token: str, now: datetime) -> PendingInvite | None:
        row = (
            await self.s.execute(
                select(InviteRow).where(
                    InviteRow.token == token,
                    InviteRow.accepted_at.is_(None),
                    InviteRow.expires_at > now,
                )
            )
        ).scalar()
        return _pending(row) if row else None

    async def pending_invite_by_email(self, email: str, now: datetime) -> PendingInvite | None:
        row = (
            await self.s.execute(
                select(InviteRow)
                .where(
                    func.lower(InviteRow.email) == email.lower(),
                    InviteRow.accepted_at.is_(None),
                    InviteRow.expires_at > now,
                )
                .order_by(InviteRow.created_at.desc())
                .limit(1)
            )
        ).scalar()
        return _pending(row) if row else None

    async def accept_invite(self, invite: PendingInvite, user_id: str, at: datetime) -> None:
        await self.s.execute(
            update(InviteRow)
            .where(InviteRow.id == invite.id)
            .values(accepted_at=at, accepted_by_user_id=user_id)
        )
        user = await self.s.get(UserRow, user_id)
        if user is not None:
            if invite.name and not user.name:
                user.name = invite.name
            if invite.phone:
                user.phone = invite.phone
            if invite.payment_method:
                user.payment_method = invite.payment_method
            if invite.payment_handle:
                user.payment_handle = invite.payment_handle
            if user.role != "admin":
                user.role = invite.role
        await self.s.flush()
        # Never log the token.
        await SqlAuditLog(self.s).record(
            audit_scope(invite, user_id),
            "invite.accepted",
            "invite",
            invite.id,
            {"role": invite.role},
        )

    async def get(self, user_id: str) -> Principal | None:
        return await get_principal(self.s, user_id)
