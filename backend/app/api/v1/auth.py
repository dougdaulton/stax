"""Sign-in: Google, emailed magic link, invite links, and the demo login (DEMO=1 only).

Sessions follow Sane: an opaque token in an httpOnly cookie, stored hashed.
Form posts redirect back to the screens, so the login page works without JS.
"""

from __future__ import annotations

import html
import logging
from datetime import timedelta
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse, Response
from sqlalchemy import select

from ...adapters.sql.base import utcnow
from ...adapters.sql.common import assistant_configured, is_family_member
from ...adapters.sql.tables import InviteRow, SettingRow, UserRow
from ...domain.access import AccessDenied, normalize_email
from ...domain.errors import NotFound
from ..deps import (
    Access,
    ClockDep,
    ContainerDep,
    CurrentUser,
    DbSession,
    MagicLinks,
    Sessions,
    TenantScope,
)
from ..schemas import ApiModel

log = logging.getLogger("stax.auth")
router = APIRouter(prefix="/auth", tags=["auth"])

INVITE_COOKIE = "stax_invite"
DEMO_ADMIN_ID_KEY = "demo_admin_user_id"
HOME = "/dashboard"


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


class Providers(ApiModel):
    demo: bool
    google: bool
    email: bool


class DemoPersona(ApiModel):
    id: str
    name: str | None
    role: str


class InvitePreview(ApiModel):
    status: str  # pending | accepted | expired | invalid
    name: str | None = None
    email: str | None = None
    inviter_name: str | None = None


def magic_link_email(url: str, minutes: int) -> str:
    link = html.escape(url, quote=True)
    return (
        '<div style="font-family:system-ui,sans-serif;max-width:480px">'
        "<h2>Your Stax sign-in link</h2>"
        f"<p>Tap to sign in. This link works once and is valid for {minutes} minutes.</p>"
        f'<p><a href="{link}" style="display:inline-block;background:#1668e3;color:#fff;'
        'padding:10px 18px;border-radius:8px;text-decoration:none">Sign in</a></p>'
        '<p style="color:#667;font-size:12px">If you didn\'t request this, ignore this email.</p>'
        "</div>"
    )


def _safe_next(value: str | None) -> str:
    # Only same-site paths, never an absolute or protocol-relative URL.
    if value and value.startswith("/") and not value.startswith("//"):
        return value
    return HOME


def _login_error(kind: str, invite: str | None = None) -> RedirectResponse:
    base = f"/invite/{quote(invite)}" if invite else "/login"
    return RedirectResponse(f"{base}?error={quote(kind)}", status_code=303)


async def start_session(
    request: Request, c: ContainerDep, sessions: Sessions, user_id: str, to: str
) -> RedirectResponse:
    token = await sessions.create(
        user_id,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    resp = RedirectResponse(to, status_code=303)
    resp.set_cookie(
        c.settings.session_cookie_name,
        token,
        max_age=c.settings.session_ttl_days * 86400,
        httponly=True,
        secure=c.settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    resp.delete_cookie(INVITE_COOKIE, path="/")
    return resp


def _invite_cookie(resp: Response, c: ContainerDep, token: str) -> None:
    resp.set_cookie(
        INVITE_COOKIE,
        token,
        max_age=3600,  # an hour to finish signing in
        httponly=True,
        secure=c.settings.cookie_secure,
        samesite="lax",
        path="/",
    )


@router.get("/me", response_model=Me)
async def me(user: CurrentUser, scope: TenantScope, s: DbSession, c: ContainerDep) -> Me:
    out = Me.model_validate(user)
    out.family = await is_family_member(s, scope, user)
    out.assistant_enabled = user.can_use_assistant and await assistant_configured(
        s, c.settings.anthropic_api_key
    )
    return out


@router.get("/providers", response_model=Providers)
async def providers(c: ContainerDep) -> Providers:
    s = c.settings
    return Providers(
        demo=s.demo,
        google=s.google_enabled and not s.demo,
        email=s.email_enabled and not s.demo,
    )


@router.post("/logout")
async def logout(request: Request, c: ContainerDep, sessions: Sessions) -> Response:
    await sessions.revoke(request.cookies.get(c.settings.session_cookie_name))
    resp = RedirectResponse("/login", status_code=303)
    resp.delete_cookie(c.settings.session_cookie_name, path="/")
    return resp


# ---- Invite links -------------------------------------------------------------


@router.get("/invite/{token}", response_model=InvitePreview)
async def invite_preview(token: str, s: DbSession, clock: ClockDep) -> InvitePreview:
    """What the invite page shows before anyone signs in. Never returns the token."""
    row = (
        await s.execute(
            select(InviteRow, UserRow.name)
            .outerjoin(UserRow, UserRow.id == InviteRow.invited_by)
            .where(InviteRow.token == token)
        )
    ).first()
    if row is None:
        return InvitePreview(status="invalid")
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
    return InvitePreview(
        status=status,
        name=invite.name if status == "pending" else None,
        email=invite.email if status == "pending" else None,
        inviter_name=(inviter or "").split(" ")[0] or None if status == "pending" else None,
    )


# ---- Google -----------------------------------------------------------------


@router.get("/google/login")
async def google_login(
    request: Request, c: ContainerDep, next: str | None = None, invite: str | None = None
) -> Response:
    oauth = request.app.state.oauth
    if oauth is None or c.settings.demo:
        raise NotFound("Google sign-in isn't configured", key="stax.error.google_not_configured")
    request.session["next"] = _safe_next(next)
    if invite:
        request.session["invite"] = invite
    redirect_uri = c.settings.public_url + c.settings.google_redirect_path
    return await oauth.google.authorize_redirect(request, redirect_uri)


async def google_callback(
    request: Request, c: ContainerDep, sessions: Sessions, access: Access, clock: ClockDep
) -> Response:
    oauth = request.app.state.oauth
    invite = request.session.pop("invite", None)
    if oauth is None:
        return _login_error("Configuration")
    try:
        token = await oauth.google.authorize_access_token(request)
    except Exception:  # noqa: BLE001 - state mismatch, denied consent, network
        log.warning("google callback failed", exc_info=True)
        return _login_error("OAuthCallback", invite)
    info = token.get("userinfo") or {}
    if not info.get("email") or not info.get("email_verified", False):
        return _login_error("AccessDenied", invite)
    try:
        person = await access.sign_in(
            info["email"],
            clock.now(),
            name=info.get("name"),
            image=info.get("picture"),
            invite_token=invite,
        )
    except AccessDenied:
        return _login_error("AccessDenied", invite)
    return await start_session(
        request, c, sessions, person.id, _safe_next(request.session.pop("next", None))
    )


router.add_api_route("/google/callback", google_callback, methods=["GET"], include_in_schema=False)


# ---- Email magic link ---------------------------------------------------------


@router.post("/magic-link")
async def request_magic_link(
    request: Request,
    c: ContainerDep,
    access: Access,
    links: MagicLinks,
    clock: ClockDep,
    email: Annotated[str, Form()],
    invite: Annotated[str | None, Form()] = None,
) -> Response:
    e = normalize_email(email)
    if not e or "@" not in e:
        return _login_error("InvalidEmail", invite)
    if c.settings.demo:
        return _login_error("Configuration", invite)
    client_ip = request.client.host if request.client else "unknown"
    if not c.signin_ip_limiter.allow(client_ip):
        log.warning("sign-in email limit reached for one client")
        return _login_error("RateLimited", invite)
    # Only send to addresses that may sign in, and at most a few per window per
    # address, but answer the same either way so the form can't be used to probe
    # the household or the per-address limit.
    since = utcnow() - timedelta(minutes=c.settings.magic_link_window_minutes)
    if (
        await access.may_sign_in(e, clock.now(), invite)
        and await links.issued_since(e, since) < c.settings.magic_link_max_per_email
    ):
        raw = await links.issue(e)
        # The link opens a confirm page; only its button uses the token, so mail
        # filters that open links ahead of people don't burn it.
        url = f"{c.settings.public_url}/login/verify?token={raw}"
        await c.mailer.send(
            to=e,
            subject="Your Stax sign-in link",
            html=magic_link_email(url, c.settings.magic_link_minutes),
        )
    base = f"/invite/{quote(invite)}" if invite else "/login"
    resp = RedirectResponse(f"{base}?verify=1", status_code=303)
    if invite:
        _invite_cookie(resp, c, invite)
    return resp


@router.post("/magic-link/consume")
async def consume_magic_link(
    request: Request,
    c: ContainerDep,
    sessions: Sessions,
    links: MagicLinks,
    access: Access,
    clock: ClockDep,
    token: Annotated[str, Form()] = "",
) -> Response:
    email = await links.consume(token)
    if email is None:
        return _login_error("Verification")
    try:
        person = await access.sign_in(
            email, clock.now(), invite_token=request.cookies.get(INVITE_COOKIE)
        )
    except AccessDenied:
        return _login_error("AccessDenied")
    return await start_session(request, c, sessions, person.id, HOME)


# ---- Demo (DEMO=1 only) --------------------------------------------------------


@router.get("/demo/personas", response_model=list[DemoPersona])
async def demo_personas(c: ContainerDep, s: DbSession) -> list[DemoPersona]:
    """The seeded people a reviewer can enter as. Empty outside demo mode."""
    if not c.settings.demo:
        return []
    rows = await s.execute(
        select(UserRow.id, UserRow.name, UserRow.role)
        .where(UserRow.deactivated_at.is_(None), UserRow.role != "admin")
        .order_by(UserRow.role, UserRow.name)
        .limit(12)
    )
    return [DemoPersona(id=r.id, name=r.name, role=r.role) for r in rows]


@router.post("/demo")
async def demo_login(
    request: Request,
    c: ContainerDep,
    sessions: Sessions,
    s: DbSession,
    username: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
    user_id: Annotated[str | None, Form(alias="userId")] = None,
) -> Response:
    """Enter the demo as the admin (demo / demo) or as a seeded persona (userId)."""
    if not c.settings.demo:
        raise NotFound("Not found", key="stax.error.not_found")
    if user_id:
        person = await s.get(UserRow, user_id)
        if person is None or person.deactivated_at is not None:
            return _login_error("DemoAuth")
        to = "/tasks" if person.role == "admin" else "/jobs"
        return await start_session(request, c, sessions, person.id, to)

    if username.strip().lower() != "demo" or password.strip().lower() != "demo":
        return _login_error("DemoAuth")
    admin_id = (
        await s.execute(select(SettingRow.value).where(SettingRow.key == DEMO_ADMIN_ID_KEY))
    ).scalar()
    if not admin_id:
        admin_id = (
            await s.execute(
                select(UserRow.id)
                .where(UserRow.role == "admin", UserRow.deactivated_at.is_(None))
                .limit(1)
            )
        ).scalar()
    if not admin_id:
        return _login_error("DemoNotReady")
    return await start_session(request, c, sessions, admin_id, "/tasks")
