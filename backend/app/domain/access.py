"""Who may sign in, and what happens when they do.

Stax is invite-only. A verified email may sign in when it is the owner's
(OWNER_EMAIL), belongs to someone already in the household, or matches a
pending invite; an invite link (its token) also lets a new address in. The
first sign-in of OWNER_EMAIL makes that person admin. Accepting an invite
copies its phone and payment details onto the person and applies its role
(never demoting an admin).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from .errors import StaxError
from .models import Principal, Role, Scope

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AccessDenied(StaxError):
    slug = "access_denied"
    status = 403


def normalize_email(email: str | None) -> str:
    return (email or "").strip().lower()


@dataclass(frozen=True)
class PendingInvite:
    id: str
    email: str | None
    name: str | None
    phone: str | None
    role: Role
    payment_method: str | None
    payment_handle: str | None
    tenant_id: str
    persona_id: str


@dataclass(frozen=True)
class AccountRecord:
    """A person as sign-in sees them."""

    principal: Principal
    deactivated: bool
    verified: bool


class AccessRepository(Protocol):
    async def find_by_email(self, email: str) -> AccountRecord | None:
        """Case-insensitive."""
        ...

    async def create(
        self, *, email: str, name: str | None, image: str | None, role: Role
    ) -> str: ...

    async def mark_signed_in(
        self, user_id: str, *, at: datetime, name: str | None, image: str | None
    ) -> None:
        """Set email_verified if unset; fill name and image only where they are empty."""
        ...

    async def pending_invite_by_token(self, token: str, now: datetime) -> PendingInvite | None: ...

    async def pending_invite_by_email(self, email: str, now: datetime) -> PendingInvite | None:
        """The newest unexpired, unaccepted invite for this address."""
        ...

    async def accept_invite(self, invite: PendingInvite, user_id: str, at: datetime) -> None:
        """Mark accepted and copy name (if the person has none), phone, payment and role
        (unless the person is admin) onto the person. Writes the audit row."""
        ...

    async def get(self, user_id: str) -> Principal | None: ...


@dataclass(frozen=True)
class AccessPolicy:
    owner_email: str | None = None

    def is_owner(self, email: str | None) -> bool:
        return bool(self.owner_email) and normalize_email(email) == normalize_email(
            self.owner_email
        )

    def initial_role(self, email: str | None) -> Role:
        return "admin" if self.is_owner(email) else "member"


class AccessService:
    def __init__(self, repo: AccessRepository, policy: AccessPolicy) -> None:
        self.repo = repo
        self.policy = policy

    async def _invite(
        self, email: str, invite_token: str | None, now: datetime
    ) -> PendingInvite | None:
        # The link's token wins over a match on the address, as before.
        if invite_token:
            found = await self.repo.pending_invite_by_token(invite_token, now)
            if found is not None:
                return found
        return await self.repo.pending_invite_by_email(email, now)

    async def may_sign_in(
        self, email: str | None, now: datetime, invite_token: str | None = None
    ) -> bool:
        e = normalize_email(email)
        if not EMAIL_RE.match(e):
            return False
        existing = await self.repo.find_by_email(e)
        if existing is not None:
            return not existing.deactivated
        if self.policy.is_owner(e):
            return True
        return await self._invite(e, invite_token, now) is not None

    async def sign_in(
        self,
        email: str | None,
        now: datetime,
        *,
        name: str | None = None,
        image: str | None = None,
        invite_token: str | None = None,
    ) -> Principal:
        """Resolve (or create) the person for a verified email, or raise AccessDenied."""
        e = normalize_email(email)
        if not await self.may_sign_in(e, now, invite_token):
            raise AccessDenied(
                "You need an invite to join Stax", key="stax.error.access_invite_required"
            )
        existing = await self.repo.find_by_email(e)
        if existing is None:
            user_id = await self.repo.create(
                email=e, name=name, image=image, role=self.policy.initial_role(e)
            )
        else:
            user_id = existing.principal.id
        await self.repo.mark_signed_in(user_id, at=now, name=name, image=image)
        invite = await self._invite(e, invite_token, now)
        if invite is not None:
            await self.repo.accept_invite(invite, user_id, now)
        principal = await self.repo.get(user_id)
        assert principal is not None
        return principal


def audit_scope(invite: PendingInvite, user_id: str) -> Scope:
    return Scope(user_id=user_id, tenant_id=invite.tenant_id, persona_id=invite.persona_id)
