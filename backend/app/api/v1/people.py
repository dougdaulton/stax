"""People, teams, invites, badge counts and push subscriptions.

Replaces the old Next.js server actions in ``app/(app)/team/actions.ts`` and the
route handlers ``/api/invites``, ``/api/badge`` and ``/api/push/subscribe``.
The old ``/api/invites/accept`` is gone: sign-in (``domain/access.py``) accepts a
pending invite by link token or email and clears the invite cookie itself.
"""

from __future__ import annotations

from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, status
from pydantic import AfterValidator, Field

from ...adapters.sql.notify import SqlBadgeRepository, SqlPushRegistry
from ...adapters.sql.people import SqlPeopleRepository
from ...domain.notify import badge_counts
from ...domain.people import AssigneeOptions as AssigneeOptionsRecord
from ...domain.people import PeopleService
from ..deps import AdminUser, Audit, ClockDep, ContainerDep, CurrentUser, DbSession, TenantScope
from ..schemas import ApiModel, Ok, Timestamp

router = APIRouter(tags=["people"])


def people_service(c: ContainerDep, s: DbSession, audit: Audit, clock: ClockDep) -> PeopleService:
    return PeopleService(
        SqlPeopleRepository(s),
        clock=clock,
        audit=audit,
        mailer=c.mailer,
        public_url=c.settings.public_url,
        email_enabled=c.settings.email_enabled,
    )


People = Annotated[PeopleService, Depends(people_service)]


# ---------------------------------------------------------------- models


class TeamMemberOut(ApiModel):
    id: str
    name: str | None
    email: str | None


class TeamOut(ApiModel):
    id: str
    name: str
    members: list[TeamMemberOut]


class PersonOut(ApiModel):
    id: str
    name: str | None
    email: str | None
    phone: str | None
    payment_method: str | None
    role: str
    pending: bool


class AssigneeTeamOut(ApiModel):
    id: str
    name: str
    member_count: int


class AssigneesOut(ApiModel):
    users: list[TeamMemberOut]
    teams: list[AssigneeTeamOut]


def _assignees(o: AssigneeOptionsRecord) -> AssigneesOut:
    return AssigneesOut.model_validate(o)


class IdOut(ApiModel):
    id: str


class NameIn(ApiModel):
    name: str = ""


class AddPersonIn(ApiModel):
    name: str = ""
    email: str | None = None


class RoleIn(ApiModel):
    role: str = ""


class EmailIn(ApiModel):
    email: str = ""


class InviteIn(ApiModel):
    name: str = ""
    email: str | None = None
    phone: str | None = None
    payment_method: str | None = None
    payment_handle: str | None = None


class CreatedInviteOut(ApiModel):
    id: str
    name: str | None
    email: str | None
    phone: str | None
    role: str
    expires_at: Timestamp
    status: Literal["pending"] = "pending"
    email_sent: bool


class CreateInviteOut(ApiModel):
    invite: CreatedInviteOut
    accept_url: str
    sms_body: str


class InviteOut(ApiModel):
    id: str
    name: str | None
    email: str | None
    phone: str | None
    role: str
    status: str
    created_at: Timestamp
    expires_at: Timestamp
    accepted_at: Timestamp | None
    # Only while the invite still works.
    accept_url: str | None


class InvitesOut(ApiModel):
    invites: list[InviteOut]


class BadgeOut(ApiModel):
    count: int
    new_jobs: int
    unread: int


def _url(value: str) -> str:
    # Checked, never rewritten: the push service matches the endpoint byte for byte.
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ValueError("Invalid subscription")
    return value


Endpoint = Annotated[str, AfterValidator(_url)]


class PushKeys(ApiModel):
    p256dh: str = Field(min_length=1)
    auth: str = Field(min_length=1)


class PushSubscriptionIn(ApiModel):
    endpoint: Endpoint
    keys: PushKeys


class SubscribeIn(ApiModel):
    subscription: PushSubscriptionIn


class UnsubscribeIn(ApiModel):
    endpoint: Endpoint


class PublicKeyOut(ApiModel):
    public_key: str | None


# ---------------------------------------------------------------- people


@router.get("/people", response_model=list[PersonOut])
async def list_people(user: AdminUser, people: People) -> list[PersonOut]:
    """Everyone not deactivated, with whether they have signed in yet."""
    return [PersonOut.model_validate(p) for p in await people.people(user)]


@router.post("/people", response_model=IdOut, status_code=status.HTTP_201_CREATED)
async def add_person(
    body: AddPersonIn, user: AdminUser, scope: TenantScope, people: People
) -> IdOut:
    """Pre-approve a member (with an email) or add a tracked one (without)."""
    return IdOut(id=await people.add_person(user, scope, body.name, body.email))


@router.get("/people/assignees", response_model=AssigneesOut)
async def assignees(user: AdminUser, scope: TenantScope, people: People) -> AssigneesOut:
    return _assignees(await people.assignees(user, scope))


@router.get("/people/{user_id}/placements", response_model=AssigneesOut)
async def placements(
    user_id: str, user: CurrentUser, scope: TenantScope, people: People
) -> AssigneesOut:
    """A captain's reach: themselves, their teammates and their teams."""
    return _assignees(await people.captain_placements(user, scope, user_id))


@router.post("/people/{user_id}/deactivate", response_model=Ok)
async def deactivate(user_id: str, user: AdminUser, scope: TenantScope, people: People) -> Ok:
    await people.deactivate(user, scope, user_id)
    return Ok()


@router.put("/people/{user_id}/role", response_model=Ok)
async def set_role(
    user_id: str, body: RoleIn, user: AdminUser, scope: TenantScope, people: People
) -> Ok:
    await people.set_role(user, scope, user_id, body.role)
    return Ok()


@router.put("/people/{user_id}/email", response_model=Ok)
async def set_email(
    user_id: str, body: EmailIn, user: AdminUser, scope: TenantScope, people: People
) -> Ok:
    await people.set_email(user, scope, user_id, body.email)
    return Ok()


# ---------------------------------------------------------------- teams


@router.get("/teams", response_model=list[TeamOut])
async def list_teams(user: AdminUser, scope: TenantScope, people: People) -> list[TeamOut]:
    return [TeamOut.model_validate(t) for t in await people.teams(user, scope)]


@router.post("/teams", response_model=IdOut, status_code=status.HTTP_201_CREATED)
async def create_team(body: NameIn, user: AdminUser, scope: TenantScope, people: People) -> IdOut:
    return IdOut(id=await people.create_team(user, scope, body.name))


@router.delete("/teams/{team_id}", response_model=Ok)
async def delete_team(team_id: str, user: AdminUser, scope: TenantScope, people: People) -> Ok:
    await people.delete_team(user, scope, team_id)
    return Ok()


@router.get("/teams/{team_id}/members", response_model=list[TeamMemberOut])
async def team_members(
    team_id: str, user: AdminUser, scope: TenantScope, people: People
) -> list[TeamMemberOut]:
    return [
        TeamMemberOut.model_validate(m) for m in await people.team_members(user, scope, team_id)
    ]


@router.put("/teams/{team_id}/members/{user_id}", response_model=Ok)
async def add_member(
    team_id: str, user_id: str, user: AdminUser, scope: TenantScope, people: People
) -> Ok:
    await people.add_member(user, scope, team_id, user_id)
    return Ok()


@router.delete("/teams/{team_id}/members/{user_id}", response_model=Ok)
async def remove_member(
    team_id: str, user_id: str, user: AdminUser, scope: TenantScope, people: People
) -> Ok:
    await people.remove_member(user, scope, team_id, user_id)
    return Ok()


# ---------------------------------------------------------------- invites


@router.post("/invites", response_model=CreateInviteOut, status_code=status.HTTP_201_CREATED)
async def create_invite(
    body: InviteIn, user: AdminUser, scope: TenantScope, people: People
) -> CreateInviteOut:
    """Invite someone by email and/or phone; returns the link and a ready-to-send text."""
    made = await people.create_invite(
        user,
        scope,
        name=body.name,
        email=body.email,
        phone=body.phone,
        payment_method=body.payment_method,
        payment_handle=body.payment_handle,
    )
    inv = made.invite
    return CreateInviteOut(
        invite=CreatedInviteOut(
            id=inv.id,
            name=inv.name,
            email=inv.email,
            phone=inv.phone,
            role=inv.role,
            expires_at=inv.expires_at,
            email_sent=made.email_sent,
        ),
        accept_url=made.accept_url,
        sms_body=made.sms_body,
    )


@router.get("/invites", response_model=InvitesOut)
async def list_invites(user: AdminUser, scope: TenantScope, people: People) -> InvitesOut:
    return InvitesOut(
        invites=[
            InviteOut(
                id=v.invite.id,
                name=v.invite.name,
                email=v.invite.email,
                phone=v.invite.phone,
                role=v.invite.role,
                status=v.status,
                created_at=v.invite.created_at,
                expires_at=v.invite.expires_at,
                accepted_at=v.invite.accepted_at,
                accept_url=v.accept_url,
            )
            for v in await people.invites(user, scope)
        ]
    )


@router.delete("/invites/{invite_id}", response_model=Ok)
async def revoke_invite(invite_id: str, user: AdminUser, scope: TenantScope, people: People) -> Ok:
    """Withdraw an unused invite; its link stops working."""
    await people.revoke_invite(user, scope, invite_id)
    return Ok()


# ---------------------------------------------------------------- badge


@router.get("/badge", response_model=BadgeOut)
async def badge(user: CurrentUser, scope: TenantScope, s: DbSession) -> BadgeOut:
    """What needs this person's attention (the app icon badge and nav dots)."""
    return BadgeOut.model_validate(await badge_counts(SqlBadgeRepository(s), scope, user))


# ---------------------------------------------------------------- push


@router.get("/push/subscribe", response_model=PublicKeyOut)
async def push_public_key(c: ContainerDep) -> PublicKeyOut:
    """The VAPID public key a browser subscribes with; null when push isn't configured."""
    s = c.settings
    return PublicKeyOut(public_key=s.vapid_public_key if s.push_enabled else None)


@router.post("/push/subscribe", response_model=Ok)
async def push_subscribe(body: SubscribeIn, user: CurrentUser, s: DbSession) -> Ok:
    sub = body.subscription
    await SqlPushRegistry(s).save(user.id, sub.endpoint, sub.keys.p256dh, sub.keys.auth)
    return Ok()


@router.delete("/push/subscribe", response_model=Ok)
async def push_unsubscribe(body: UnsubscribeIn, user: CurrentUser, s: DbSession) -> Ok:
    """Only your own subscription can be removed."""
    await SqlPushRegistry(s).remove(user.id, body.endpoint)
    return Ok()
