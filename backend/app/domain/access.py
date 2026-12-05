"""Who in the household a signed-in account is, and who may join.

Signing in is Sane's job: Google or an emailed link, a Sane account
(``sane.users``) and Sane's session. This decides what that account is in
Stax. The household's people are Stax's own (``stax.users``), because some
never sign in (crew added by name); a person who does is linked to their
account the first time.

Stax is invite-only, whatever Sane's sign-up gate lets in. A signed-in
account with a proved email is let in when it is already linked to a person,
when its email is a person's in the household (it is linked then), when it is
the owner's (OWNER_EMAIL, made admin on first sign-in), or when it holds an
invite: the invite link's token (kept in a cookie while they sign in) or a
pending invite to that address. Accepting an invite copies its phone and
payment details onto the person and applies its role (never demoting an
admin). Anyone else is ``not_a_member``.

The household role is mirrored onto the account's membership of Stax's group
on every visit (app/roles.py), so a role changed anywhere in Stax reaches Sane.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from .errors import StaxError
from .models import Principal, Role, Scope

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class NotAMember(StaxError):
    """Signed in, but not one of the household's people (and not invited)."""

    slug = "not_a_member"
    status = 403


def normalize_email(email: str | None) -> str:
    return (email or "").strip().lower()


@dataclass(frozen=True)
class Account:
    """A Sane account, as far as Stax needs to know it."""

    id: str
    email: str | None
    name: str | None
    email_verified: bool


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
class PersonRecord:
    """A person as sign-in sees them."""

    principal: Principal
    account_id: str | None
    deactivated: bool


class AccessRepository(Protocol):
    async def find_by_account(self, account_id: str) -> PersonRecord | None: ...

    async def find_by_email(self, email: str) -> PersonRecord | None:
        """Case-insensitive."""
        ...

    async def create(self, *, email: str, name: str | None, role: Role, account_id: str) -> str: ...

    async def mark_signed_in(
        self, user_id: str, *, account_id: str, at: datetime, name: str | None
    ) -> None:
        """Link the account; set email_verified if unset; fill name only where empty."""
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

    async def sync_membership(self, account_id: str, role: Role) -> None:
        """Make the account's membership of Stax's group carry this role."""
        ...


@dataclass(frozen=True)
class AccessPolicy:
    owner_email: str | None = None

    def is_owner(self, email: str | None) -> bool:
        return bool(self.owner_email) and normalize_email(email) == normalize_email(
            self.owner_email
        )

    def initial_role(self, email: str | None) -> Role:
        return "admin" if self.is_owner(email) else "member"


def _not_a_member() -> NotAMember:
    return NotAMember("You need an invite to join Stax", key="stax.error.access_invite_required")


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

    async def join(
        self, account: Account, now: datetime, *, invite_token: str | None = None
    ) -> Principal:
        """The household person for a signed-in account, linking or adding them if they may.

        Raises ``NotAMember`` for an account that isn't one of the household's
        people and may not become one.
        """
        linked = await self.repo.find_by_account(account.id)
        if linked is not None:
            if linked.deactivated:
                raise _not_a_member()
            await self.repo.sync_membership(account.id, linked.principal.role)
            return linked.principal

        email = normalize_email(account.email)
        if not (account.email_verified and EMAIL_RE.match(email)):
            raise _not_a_member()
        invite = await self._invite(email, invite_token, now)
        existing = await self.repo.find_by_email(email)
        if existing is not None:
            # Someone already in the household (added by an admin, or from
            # before Sane): this account is theirs from now on.
            if existing.deactivated or existing.account_id not in (None, account.id):
                raise _not_a_member()
            user_id = existing.principal.id
        elif invite is not None or self.policy.is_owner(email):
            user_id = await self.repo.create(
                email=email,
                name=account.name,
                role=self.policy.initial_role(email),
                account_id=account.id,
            )
        else:
            raise _not_a_member()
        await self.repo.mark_signed_in(user_id, account_id=account.id, at=now, name=account.name)
        if invite is not None:
            await self.repo.accept_invite(invite, user_id, now)
        principal = await self.repo.get(user_id)
        assert principal is not None
        await self.repo.sync_membership(account.id, principal.role)
        return principal


def audit_scope(invite: PendingInvite, user_id: str) -> Scope:
    return Scope(user_id=user_id, tenant_id=invite.tenant_id, persona_id=invite.persona_id)
