"""Request dependencies: DB session, the signed-in person, the tenant scope, shared ports.

Who is signed in is Sane's answer: Sane's session cookie, looked up with
Sane's own session functions. Who that account is in the household, and
whether it may use Stax at all, is ``AccessService.join``. Domain routers
build their services from these (see api/v1/*.py).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Cookie, Depends, Request
from sane_core.auth.deps import SESSION_COOKIE_NAME
from sane_core.auth.models import User
from sane_core.auth.service import get_session_by_token
from sane_core.i18n.locale import set_current_locale
from sqlalchemy.ext.asyncio import AsyncSession

from ..adapters.sql.access import SqlAccessRepository
from ..adapters.sql.common import SqlAuditLog
from ..adapters.standalone.notify import make_notifier
from ..domain.access import AccessService, Account
from ..domain.clock import Clock
from ..domain.errors import AdminRequired, Forbidden, NotAuthenticated
from ..domain.models import Principal, Scope
from ..domain.ports import AuditLog, Notifier
from .container import Container


def container(request: Request) -> Container:
    return request.app.state.container


ContainerDep = Annotated[Container, Depends(container)]


async def db_session(c: ContainerDep) -> AsyncIterator[AsyncSession]:
    async for s in c.db.session():
        yield s


# scope="function" (as Sane's own DbSession): the commit runs before the
# response is sent, so a failed write is never answered with a 2xx, and a
# person who just joined is saved before their next request.
DbSession = Annotated[AsyncSession, Depends(db_session, scope="function")]


def clock(c: ContainerDep) -> Clock:
    return c.clock


ClockDep = Annotated[Clock, Depends(clock)]


# Holds an invite link's token while its holder signs in (set by
# POST /api/v1/invite-links/{token}/hold), so joining can claim that invite.
INVITE_COOKIE = "stax_invite"


async def group_id(c: ContainerDep) -> str:
    """Stax's group: the Sane group the household lives in."""
    return await c.group_id()


GroupId = Annotated[str, Depends(group_id)]


async def signed_in_account(
    s: DbSession,
    session_cookie: Annotated[str | None, Cookie(alias=SESSION_COOKIE_NAME)] = None,
) -> User:
    """The Sane account of the signed-in session, or 401 ``not_authenticated``.

    Sane's own ``get_current_user`` does the same through Sane's engine; this
    reads the same tables through Stax's, so a request uses one connection.
    """
    session = await get_session_by_token(s, session_cookie) if session_cookie else None
    if session is None:
        raise NotAuthenticated("Sign in first", key="stax.error.sign_in_first")
    user = session.user
    # Answer in the account's language, if they chose one (as Sane does).
    set_current_locale(user.preferred_language)
    return user


SignedInAccount = Annotated[User, Depends(signed_in_account)]


def access_service(c: ContainerDep, s: DbSession, group: GroupId) -> AccessService:
    return AccessService(SqlAccessRepository(s, group), c.policy)


Access = Annotated[AccessService, Depends(access_service)]


async def current_user(
    request: Request, user: SignedInAccount, access: Access, clock: ClockDep
) -> Principal:
    """The signed-in account's person in the household (joining it if they may).

    403 ``not_a_member`` for an account that isn't one and may not become one.
    """
    account = Account(
        id=user.id,
        email=user.email,
        name=user.display_name,
        email_verified=user.email_verified_at is not None,
    )
    return await access.join(account, clock.now(), invite_token=request.cookies.get(INVITE_COOKIE))


CurrentUser = Annotated[Principal, Depends(current_user)]


async def admin_user(user: CurrentUser) -> Principal:
    if not user.is_admin:
        raise AdminRequired("Only an admin can do that", key="stax.error.admin_only")
    return user


AdminUser = Annotated[Principal, Depends(admin_user)]


async def assistant_user(user: CurrentUser) -> Principal:
    if not user.can_use_assistant:
        raise Forbidden(
            "The assistant is for admins and captains", key="stax.error.assistant_roles"
        )
    return user


AssistantUser = Annotated[Principal, Depends(assistant_user)]


async def tenant_scope(c: ContainerDep, user: CurrentUser, group: GroupId) -> Scope:
    """The whole household lives in Stax's one group, under one persona.

    The group is a real ``sane.tenants`` row, and every signed-in person's
    account is a member of it (``current_user``). Sane's ``get_tenant_scope``
    would need Sane's tenancy firewall and persona rows, which one household
    doesn't use. ``user_id`` is the person (``stax.users``), which Stax's rows
    point at.
    """
    return Scope(user_id=user.id, tenant_id=group, persona_id=c.settings.stax_persona_id)


TenantScope = Annotated[Scope, Depends(tenant_scope)]


def audit_log(s: DbSession) -> AuditLog:
    return SqlAuditLog(s)


Audit = Annotated[AuditLog, Depends(audit_log)]


def notifier(c: ContainerDep, s: DbSession) -> Notifier:
    return c.notifier or make_notifier(c, s)


NotifierDep = Annotated[Notifier, Depends(notifier)]
