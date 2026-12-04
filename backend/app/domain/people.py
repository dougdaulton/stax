"""People, teams and invitations: who is in the household and how they are grouped.

Ported from the old ``app/(app)/team/actions.ts``, ``lib/teams.ts`` and
``app/api/invites/route.ts``. Every write here is admin-only (the API checks
the role; the service re-checks so no caller can skip it). Error messages are
the ones the Team screen already shows.

People (``users``) sit above tenancy, as identity does in Sane; teams, invites
and their audit rows belong to the tenant in ``scope``.
"""

from __future__ import annotations

import logging
import re
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal, Protocol

from .access import EMAIL_RE
from .clock import Clock
from .emails import first_name, invite_email
from .errors import AdminRequired, Conflict, Forbidden, NotFound, ValidationFailed
from .models import PAYMENT_METHODS, ROLES, PaymentMethod, Principal, Role, Scope
from .ports import AuditLog, Mailer

log = logging.getLogger("stax.people")

# The invite email promises seven days; keep the two together.
INVITE_DAYS = 7
TEAM_NAME_MAX = 100
PERSON_NAME_MAX = 120
PAYMENT_HANDLE_MAX = 120
PHONE_RE = re.compile(r"^[+\d][\d\s\-().]*$")

InviteStatus = Literal["pending", "accepted", "expired"]


# ---------------------------------------------------------------- records


@dataclass(frozen=True)
class TeamMember:
    id: str
    name: str | None
    email: str | None


@dataclass(frozen=True)
class TeamWithMembers:
    id: str
    name: str
    members: list[TeamMember] = field(default_factory=list)


@dataclass(frozen=True)
class Person:
    id: str
    name: str | None
    email: str | None
    phone: str | None
    payment_method: PaymentMethod | None
    role: Role
    # True until they first sign in (pre-approved, or added with no email).
    pending: bool


@dataclass(frozen=True)
class AssigneeTeam:
    id: str
    name: str
    member_count: int


@dataclass(frozen=True)
class AssigneeOptions:
    users: list[TeamMember]
    teams: list[AssigneeTeam]


@dataclass(frozen=True)
class PersonRef:
    """What the role and email rules need to know about the person being changed."""

    id: str
    role: Role
    email: str | None


@dataclass(frozen=True)
class NewInvite:
    name: str
    email: str | None
    phone: str | None
    payment_method: PaymentMethod | None
    payment_handle: str | None
    token: str
    role: Role
    invited_by: str
    expires_at: datetime


@dataclass(frozen=True)
class InviteRecord:
    id: str
    name: str | None
    email: str | None
    phone: str | None
    role: Role
    token: str
    created_at: datetime
    expires_at: datetime
    accepted_at: datetime | None

    def status(self, now: datetime) -> InviteStatus:
        if self.accepted_at is not None:
            return "accepted"
        return "expired" if self.expires_at < now else "pending"


@dataclass(frozen=True)
class CreatedInvite:
    invite: InviteRecord
    accept_url: str
    sms_body: str
    email_sent: bool


@dataclass(frozen=True)
class InviteView:
    """An invite as the admin's list shows it. The link only while it still works."""

    invite: InviteRecord
    status: InviteStatus
    accept_url: str | None


# ---------------------------------------------------------------- repository


class PeopleRepository(Protocol):
    # People (identity: not tenant-scoped)
    async def list_people(self) -> list[Person]:
        """Everyone not deactivated, by name."""
        ...

    async def get_person(self, user_id: str) -> PersonRef | None: ...

    async def email_owner(self, email: str) -> str | None:
        """The id of whoever uses this address (case-insensitive), if anyone."""
        ...

    async def add_person(self, name: str, email: str | None) -> str: ...

    async def deactivate(self, user_id: str, at: datetime) -> None: ...

    async def set_role(self, user_id: str, role: Role) -> None: ...

    async def set_email(self, user_id: str, email: str) -> None: ...

    async def other_active_admin(self, user_id: str) -> bool:
        """Is there an admin, other than this person, who isn't deactivated?"""
        ...

    async def active_people(self) -> list[TeamMember]: ...

    # Teams (tenant-scoped)
    async def list_teams(self, scope: Scope) -> list[TeamWithMembers]:
        """Teams by name, members by name (deactivated members included, as before)."""
        ...

    async def team_name(self, scope: Scope, team_id: str) -> str | None: ...

    async def create_team(self, scope: Scope, name: str) -> str: ...

    async def delete_team(self, scope: Scope, team_id: str) -> None:
        """Hard delete; memberships, the team's list and its tasks go with it."""
        ...

    async def team_has_live_tasks(self, scope: Scope, team_id: str) -> bool:
        """Any task assigned to the team that is neither deleted nor paid."""
        ...

    async def team_has_history(self, scope: Scope, team_id: str) -> bool:
        """Paid or deleted tasks (outside the team's own list) or work days still name
        the team. Deleting it would orphan them, so the database refuses."""
        ...

    async def add_member(self, team_id: str, user_id: str) -> None:
        """Idempotent."""
        ...

    async def remove_member(self, team_id: str, user_id: str) -> None: ...

    async def team_members(self, scope: Scope, team_id: str) -> list[TeamMember]:
        """Active members, by name."""
        ...

    async def teams_of(self, scope: Scope, user_id: str) -> list[AssigneeTeam]:
        """The teams this person is on, by name (member_count left at 0)."""
        ...

    async def active_members_of(self, team_ids: list[str]) -> list[TeamMember]: ...

    async def all_teams_with_counts(self, scope: Scope) -> list[AssigneeTeam]: ...

    async def principal(self, user_id: str) -> Principal | None: ...

    # Invites (tenant-scoped)
    async def create_invite(self, scope: Scope, invite: NewInvite) -> InviteRecord: ...

    async def list_invites(self, scope: Scope) -> list[InviteRecord]:
        """Newest first."""
        ...

    async def get_invite(self, scope: Scope, invite_id: str) -> InviteRecord | None: ...

    async def delete_invite(self, scope: Scope, invite_id: str) -> None: ...


# ---------------------------------------------------------------- validation


def _required_id(value: str | None) -> str:
    if not value:
        raise ValidationFailed("Missing id", key="stax.error.missing_id")
    return value


def clean_team_name(name: str | None) -> str:
    n = (name or "").strip()
    if not n:
        raise ValidationFailed("Team name is required", key="stax.error.team_name_required")
    if len(n) > TEAM_NAME_MAX:
        raise ValidationFailed("Team name is too long", key="stax.error.team_name_too_long")
    return n


def clean_person_name(name: str | None) -> str:
    n = (name or "").strip()
    if not n:
        raise ValidationFailed("Name is required", key="stax.error.name_required")
    if len(n) > PERSON_NAME_MAX:
        raise ValidationFailed("Name is too long", key="stax.error.name_too_long")
    return n


def clean_email(email: str | None) -> str:
    e = (email or "").strip().lower()
    if not EMAIL_RE.match(e):
        raise ValidationFailed("Enter a valid email", key="stax.error.email_invalid")
    return e


def _blank(value: str | None) -> str | None:
    v = (value or "").strip()
    return v or None


def clean_phone(phone: str | None) -> str | None:
    p = _blank(phone)
    if p is None:
        return None
    if not (7 <= len(p) <= 20) or not PHONE_RE.match(p):
        raise ValidationFailed("Invalid phone number", key="stax.error.phone_invalid")
    return p


def _role(role: str) -> Role:
    if role not in ROLES:
        raise ValidationFailed("Invalid role", key="stax.error.role_invalid")
    return role  # type: ignore[return-value]


def _payment_method(method: str | None) -> PaymentMethod | None:
    if not method:
        return None
    if method not in PAYMENT_METHODS:
        raise ValidationFailed("Invalid payment method", key="stax.error.payment_method_invalid")
    return method  # type: ignore[return-value]


def new_invite_token() -> str:
    """24 random bytes, base64url without padding (as Node's ``base64url``)."""
    return secrets.token_urlsafe(24)


# ---------------------------------------------------------------- service


class PeopleService:
    """The household roster: people, roles, teams, invitations."""

    def __init__(
        self,
        repo: PeopleRepository,
        *,
        clock: Clock,
        audit: AuditLog,
        mailer: Mailer,
        public_url: str,
        email_enabled: bool,
    ) -> None:
        self.repo = repo
        self.clock = clock
        self.audit = audit
        self.mailer = mailer
        self.public_url = public_url.rstrip("/")
        self.email_enabled = email_enabled

    @staticmethod
    def _admin(actor: Principal) -> None:
        if not actor.is_admin:
            raise AdminRequired("Only an admin can do that", key="stax.error.admin_only")

    # ---- reads

    async def people(self, actor: Principal) -> list[Person]:
        self._admin(actor)
        return await self.repo.list_people()

    async def teams(self, actor: Principal, scope: Scope) -> list[TeamWithMembers]:
        self._admin(actor)
        return await self.repo.list_teams(scope)

    async def assignees(self, actor: Principal, scope: Scope) -> AssigneeOptions:
        """Every active person (admins too, so an admin can take work) and every team."""
        self._admin(actor)
        return AssigneeOptions(
            users=await self.repo.active_people(),
            teams=await self.repo.all_teams_with_counts(scope),
        )

    async def team_members(self, actor: Principal, scope: Scope, team_id: str) -> list[TeamMember]:
        self._admin(actor)
        if await self.repo.team_name(scope, team_id) is None:
            raise NotFound("Team not found", key="stax.error.team_not_found")
        return await self.repo.team_members(scope, team_id)

    async def captain_placements(
        self, actor: Principal, scope: Scope, captain_id: str
    ) -> AssigneeOptions:
        """Where a captain may place work: themselves, their teammates, their teams.

        Never beyond. A person may ask for their own; an admin for anyone's.
        """
        if actor.id != captain_id and not actor.is_admin:
            raise Forbidden(
                "You can only see your own placements", key="stax.error.own_placements_only"
            )
        teams = await self.repo.teams_of(scope, captain_id)
        by_id: dict[str, TeamMember] = {}
        me = await self.repo.principal(captain_id)
        if me is not None:
            by_id[me.id] = TeamMember(id=me.id, name=me.name, email=me.email)
        if teams:
            for m in await self.repo.active_members_of([t.id for t in teams]):
                # Insertion order stays (you first), the details are the latest.
                by_id[m.id] = m
        return AssigneeOptions(users=list(by_id.values()), teams=teams)

    # ---- people

    async def add_person(self, actor: Principal, scope: Scope, name: str, email: str | None) -> str:
        """Pre-approve someone so they can be assigned work before they sign in.

        With an email they are "pending" and become this record the first time
        they sign in with it; without one they are a "tracked" record the admin
        manages for them (no login).
        """
        self._admin(actor)
        clean_name = clean_person_name(name)
        clean = clean_email(email) if email and email.strip() else None
        if clean and await self.repo.email_owner(clean):
            raise Conflict(
                "Someone with that email is already in Stax", key="stax.error.user_exists"
            )
        user_id = await self.repo.add_person(clean_name, clean)
        if clean and self.email_enabled and self.public_url:
            inviter = first_name(actor.name)
            try:
                await self.mailer.send(
                    to=clean,
                    subject=f"{inviter} added you to Stax",
                    html=invite_email(inviter, self.public_url, INVITE_DAYS),
                )
            except Exception:  # noqa: BLE001 - the member exists; the email is a courtesy
                log.warning("add-member email failed", exc_info=True)
        await self.audit.record(
            scope,
            "member.preapproved",
            "user",
            user_id,
            {"email": clean, "tracked": clean is None},
        )
        return user_id

    async def deactivate(self, actor: Principal, scope: Scope, user_id: str) -> None:
        """Drop someone from rosters and pickers. Admins and yourself are protected."""
        self._admin(actor)
        _required_id(user_id)
        if user_id == actor.id:
            raise Forbidden("You can't deactivate yourself", key="stax.error.self_deactivate")
        target = await self.repo.get_person(user_id)
        if target is None:
            raise NotFound("User not found", key="stax.error.user_not_found")
        if target.role == "admin":
            raise Forbidden("Can't deactivate an admin", key="stax.error.admin_deactivate")
        await self.repo.deactivate(user_id, self.clock.now())
        await self.audit.record(scope, "member.deactivated", "user", user_id)

    async def set_role(self, actor: Principal, scope: Scope, user_id: str, role: str) -> None:
        self._admin(actor)
        _required_id(user_id)
        new_role = _role(role)
        if user_id == actor.id:
            raise Forbidden("You can't change your own role", key="stax.error.self_role_change")
        target = await self.repo.get_person(user_id)
        if target is None:
            raise NotFound("User not found", key="stax.error.user_not_found")
        # Never leave the household without an admin.
        if (
            target.role == "admin"
            and new_role != "admin"
            and not await self.repo.other_active_admin(user_id)
        ):
            raise Conflict("There must be at least one admin", key="stax.error.last_admin")
        await self.repo.set_role(user_id, new_role)
        await self.audit.record(scope, "user.role_changed", "user", user_id, {"role": new_role})

    async def set_email(self, actor: Principal, scope: Scope, user_id: str, email: str) -> None:
        """Set or change a member's email; gives a tracked member a way to sign in."""
        self._admin(actor)
        _required_id(user_id)
        clean = clean_email(email)
        target = await self.repo.get_person(user_id)
        if target is None:
            raise NotFound("User not found", key="stax.error.user_not_found")
        if target.role == "admin":
            raise Forbidden(
                "Can't change an admin's email here", key="stax.error.admin_email_locked"
            )
        owner = await self.repo.email_owner(clean)
        if owner is not None and owner != user_id:
            raise Conflict("Another member already uses that email", key="stax.error.email_in_use")
        await self.repo.set_email(user_id, clean)
        await self.audit.record(scope, "member.email_set", "user", user_id)

    # ---- teams

    async def create_team(self, actor: Principal, scope: Scope, name: str) -> str:
        self._admin(actor)
        clean = clean_team_name(name)
        team_id = await self.repo.create_team(scope, clean)
        await self.audit.record(scope, "team.created", "team", team_id, {"name": clean})
        return team_id

    async def delete_team(self, actor: Principal, scope: Scope, team_id: str) -> None:
        self._admin(actor)
        _required_id(team_id)
        if await self.repo.team_name(scope, team_id) is None:
            raise NotFound("Team not found", key="stax.error.team_not_found")
        if await self.repo.team_has_live_tasks(scope, team_id):
            raise Conflict(
                "This team still has assigned tasks — unassign them first",
                key="stax.error.team_has_tasks",
            )
        if await self.repo.team_has_history(scope, team_id):
            # Postgres would refuse the delete (those rows reference the team); the
            # old app showed "Could not delete team". Say why instead.
            raise Conflict(
                "This team has finished work on record, so it can't be deleted",
                key="stax.error.team_has_history",
            )
        await self.repo.delete_team(scope, team_id)
        await self.audit.record(scope, "team.deleted", "team", team_id)

    async def _team_and_person(self, scope: Scope, team_id: str, user_id: str) -> None:
        _required_id(team_id)
        _required_id(user_id)
        if await self.repo.team_name(scope, team_id) is None:
            raise NotFound("Team not found", key="stax.error.team_not_found")
        if await self.repo.get_person(user_id) is None:
            raise NotFound("User not found", key="stax.error.user_not_found")

    async def add_member(self, actor: Principal, scope: Scope, team_id: str, user_id: str) -> None:
        self._admin(actor)
        await self._team_and_person(scope, team_id, user_id)
        await self.repo.add_member(team_id, user_id)
        await self.audit.record(scope, "team.member_added", "team", team_id, {"userId": user_id})

    async def remove_member(
        self, actor: Principal, scope: Scope, team_id: str, user_id: str
    ) -> None:
        self._admin(actor)
        _required_id(team_id)
        _required_id(user_id)
        if await self.repo.team_name(scope, team_id) is None:
            raise NotFound("Team not found", key="stax.error.team_not_found")
        await self.repo.remove_member(team_id, user_id)
        await self.audit.record(scope, "team.member_removed", "team", team_id, {"userId": user_id})

    # ---- invites

    def accept_url(self, token: str) -> str:
        return f"{self.public_url}/invite/{token}"

    async def create_invite(
        self,
        actor: Principal,
        scope: Scope,
        *,
        name: str,
        email: str | None = None,
        phone: str | None = None,
        payment_method: str | None = None,
        payment_handle: str | None = None,
    ) -> CreatedInvite:
        """A link-and-email invitation, good for seven days, joining as a member."""
        self._admin(actor)
        clean_name = clean_person_name(name)
        clean_mail = clean_email(email) if _blank(email) else None
        clean_phone_ = clean_phone(phone)
        method = _payment_method(payment_method)
        handle = _blank(payment_handle)
        if handle and len(handle) > PAYMENT_HANDLE_MAX:
            raise ValidationFailed(
                "Payment handle is too long", key="stax.error.payment_handle_too_long"
            )
        if not clean_mail and not clean_phone_:
            raise ValidationFailed(
                "Provide at least an email or a phone number",
                key="stax.error.email_or_phone_required",
            )

        invite = await self.repo.create_invite(
            scope,
            NewInvite(
                name=clean_name,
                email=clean_mail,
                phone=clean_phone_,
                payment_method=method,
                payment_handle=handle,
                token=new_invite_token(),
                role="member",
                invited_by=actor.id,
                expires_at=self.clock.now() + timedelta(days=INVITE_DAYS),
            ),
        )
        url = self.accept_url(invite.token)
        inviter = first_name(actor.name)
        sms_body = f"{inviter} invited you to Stax — track your jobs and get paid: {url}"

        email_sent = False
        if clean_mail:
            try:
                await self.mailer.send(
                    to=clean_mail,
                    subject=f"{inviter} invited you to Stax",
                    html=invite_email(inviter, url, INVITE_DAYS),
                )
                email_sent = True
            except Exception:  # noqa: BLE001 - the invite stands; the admin can text the link
                log.warning("invite email failed", exc_info=True)

        # Never the token: it is the invite.
        await self.audit.record(
            scope,
            "invite.created",
            "invite",
            invite.id,
            {
                "name": clean_name,
                "email": clean_mail,
                "phone": clean_phone_,
                "emailSent": email_sent,
            },
        )
        return CreatedInvite(
            invite=invite, accept_url=url, sms_body=sms_body, email_sent=email_sent
        )

    async def invites(self, actor: Principal, scope: Scope) -> list[InviteView]:
        self._admin(actor)
        now = self.clock.now()
        out = []
        for inv in await self.repo.list_invites(scope):
            status = inv.status(now)
            out.append(
                InviteView(
                    invite=inv,
                    status=status,
                    accept_url=self.accept_url(inv.token) if status == "pending" else None,
                )
            )
        return out

    async def revoke_invite(self, actor: Principal, scope: Scope, invite_id: str) -> None:
        """Withdraw an invite nobody has used yet, so its link stops working.

        An accepted invite is the record of how someone joined; deactivate the
        person instead.
        """
        self._admin(actor)
        invite = await self.repo.get_invite(scope, _required_id(invite_id))
        if invite is None:
            raise NotFound("Invite not found", key="stax.error.invite_not_found")
        if invite.accepted_at is not None:
            raise Conflict("That invite was already accepted", key="stax.error.invite_accepted")
        await self.repo.delete_invite(scope, invite_id)
        await self.audit.record(scope, "invite.revoked", "invite", invite_id, {"name": invite.name})
