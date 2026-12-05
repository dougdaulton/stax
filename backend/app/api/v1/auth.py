"""The signed-in person, invite links, and the demo's people (DEMO=1 only).

Signing in and out is Sane's (``/api/v1/auth/*``): Google, the emailed link,
Sane's session cookie, ``/auth/providers`` and ``/auth/logout``. Stax adds:

* ``GET /me``: the signed-in person as the household knows them (role, phone,
  payment details, what the navigation shows). The first visit links the
  account to its person, or adds them from an invite (``deps.current_user``).
* ``GET /invite-links/{token}``: what an invite link's page shows before sign-in.
* ``POST /invite-links/{token}/hold``: keeps the link's token in a cookie for an
  hour while its holder signs in, so they are let in with whatever address
  they sign in with (as before).
* ``GET /demo/people`` and ``POST /demo/enter``: on a demo site, enter as any
  of the seeded people. Each gets a Sane account the first time, and a Sane
  session.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Form, Header, Request, Response
from fastapi.responses import RedirectResponse
from sane_core.auth.deps import set_session_cookie
from sane_core.auth.models import User
from sane_core.auth.service import create_session, create_user, get_user_by_email
from sane_core.security.ratelimit import client_ip
from sqlalchemy import select

from ...adapters.sql.common import assistant_configured, is_family_member
from ...adapters.sql.tables import InviteRow, SettingRow, UserRow
from ...domain.errors import NotFound
from ..deps import (
    INVITE_COOKIE,
    ClockDep,
    ContainerDep,
    CurrentUser,
    DbSession,
    TenantScope,
)
from ..schemas import ApiModel

router = APIRouter(tags=["auth"])

DEMO_ADMIN_ID_KEY = "demo_admin_user_id"
INVITE_HOLD_SECONDS = 3600


class Me(ApiModel):
    id: str
    name: str | None
    email: str | None
    image: str | None
    role: str
    phone: str | None
    payment_method: str | None
    payment_handle: str | None
    notify_pref: str
    # What the navigation shows this person.
    family: bool = False
    assistant_enabled: bool = False


class DemoPerson(ApiModel):
    id: str
    name: str | None
    role: str


class InvitePreview(ApiModel):
    status: str  # pending | accepted | expired | invalid
    name: str | None = None
    email: str | None = None
    inviter_name: str | None = None


@router.get("/me", response_model=Me)
async def me(user: CurrentUser, scope: TenantScope, s: DbSession, c: ContainerDep) -> Me:
    """The signed-in person. 401 signed out; 403 ``not_a_member`` not in the household."""
    out = Me.model_validate(user)
    out.family = await is_family_member(s, scope, user)
    out.assistant_enabled = user.can_use_assistant and await assistant_configured(
        s, c.settings.anthropic_api_key
    )
    return out


# ---- Invite links -------------------------------------------------------------


async def _invite_status(s: DbSession, clock: ClockDep, token: str):
    row = (
        await s.execute(
            select(InviteRow, UserRow.name)
            .outerjoin(UserRow, UserRow.id == InviteRow.invited_by)
            .where(InviteRow.token == token)
        )
    ).first()
    if row is None:
        return "invalid", None, None
    invite, inviter = row
    expires = (
        invite.expires_at
        if invite.expires_at.tzinfo
        else invite.expires_at.replace(tzinfo=clock.now().tzinfo)
    )
    status = (
        "accepted"
        if invite.accepted_at is not None
        else "expired"
        if expires < clock.now()
        else "pending"
    )
    return status, invite, inviter


@router.get("/invite-links/{token}", response_model=InvitePreview)
async def invite_preview(token: str, s: DbSession, clock: ClockDep) -> InvitePreview:
    """What the invite page shows before anyone signs in. Never returns the token."""
    status, invite, inviter = await _invite_status(s, clock, token)
    if status != "pending" or invite is None:
        return InvitePreview(status=status)
    return InvitePreview(
        status=status,
        name=invite.name,
        email=invite.email,
        inviter_name=(inviter or "").split(" ")[0] or None,
    )


@router.post("/invite-links/{token}/hold", status_code=204)
async def hold_invite(
    token: str, s: DbSession, clock: ClockDep, c: ContainerDep, response: Response
) -> None:
    """Keep a pending invite's token while its holder signs in (an hour).

    Their first visit after signing in claims it (``deps.current_user``), so
    they are let in whichever address or Google account they sign in with.
    404 for a token that isn't a pending invite.
    """
    status, _invite, _inviter = await _invite_status(s, clock, token)
    if status != "pending":
        raise NotFound("Not found", key="stax.error.not_found")
    response.set_cookie(
        INVITE_COOKIE,
        token,
        max_age=INVITE_HOLD_SECONDS,
        httponly=True,
        secure=c.settings.cookie_secure,
        samesite="lax",
        path="/",
    )


# ---- Demo (DEMO=1 only) --------------------------------------------------------


def _require_demo(c: ContainerDep) -> None:
    if not c.settings.demo:
        raise NotFound("Not found", key="stax.error.not_found")


async def _demo_admin_id(s: DbSession) -> str | None:
    admin_id = (
        await s.execute(select(SettingRow.value).where(SettingRow.key == DEMO_ADMIN_ID_KEY))
    ).scalar()
    if admin_id:
        return admin_id
    return (
        await s.execute(
            select(UserRow.id)
            .where(UserRow.role == "admin", UserRow.deactivated_at.is_(None))
            .order_by(UserRow.created_at)
            .limit(1)
        )
    ).scalar()


@router.get("/demo/people", response_model=list[DemoPerson])
async def demo_people(c: ContainerDep, s: DbSession) -> list[DemoPerson]:
    """The seeded people (not the admin) a reviewer can enter as. 404 outside a demo."""
    _require_demo(c)
    rows = await s.execute(
        select(UserRow.id, UserRow.name, UserRow.role)
        .where(UserRow.deactivated_at.is_(None), UserRow.role != "admin")
        .order_by(UserRow.role, UserRow.name)
        .limit(12)
    )
    return [DemoPerson(id=r.id, name=r.name, role=r.role) for r in rows]


async def _account_for(s: DbSession, person: UserRow) -> User:
    """The person's Sane account, made (with a proved email) the first time."""
    if person.account_id:
        account = await s.get(User, person.account_id)
        if account is not None and account.deleted_at is None:
            return account
    email = person.email or f"demo-{person.id}@example.com"
    account = await get_user_by_email(s, email)
    if account is None:
        account = await create_user(s, email=email, email_verified=True)
    account.display_name = account.display_name or person.name
    person.account_id = account.id
    await s.flush()
    return account


@router.post("/demo/enter")
async def demo_enter(
    request: Request,
    c: ContainerDep,
    s: DbSession,
    user_id: Annotated[str | None, Form(alias="userId")] = None,
    user_agent: Annotated[str | None, Header()] = None,
) -> Response:
    """Sign in to the demo as its admin, or as a seeded person (``userId``).

    A form post: it answers with a redirect (the admin to /tasks, anyone else
    to /jobs), so the login page works without JavaScript. Demo accounts have
    no two-step sign-in.
    """
    _require_demo(c)
    person_id = user_id or await _demo_admin_id(s)
    person = await s.get(UserRow, person_id) if person_id else None
    if person is None or person.deactivated_at is not None:
        return RedirectResponse("/login?error=DemoNotReady", status_code=303)
    account = await _account_for(s, person)
    _session, token = await create_session(
        s, user=account, user_agent=user_agent, ip_address=client_ip(request)
    )
    resp = RedirectResponse("/tasks" if person.role == "admin" else "/jobs", status_code=303)
    set_session_cookie(resp, token)
    return resp
