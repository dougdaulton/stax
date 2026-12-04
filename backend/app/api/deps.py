"""Request dependencies: DB session, the signed-in person, the tenant scope, shared ports.

Domain routers build their services from these (see api/v1/*.py).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ..adapters.sql.access import SqlAccessRepository
from ..adapters.sql.auth_store import MagicLinkStore, SessionStore
from ..adapters.sql.common import SqlAuditLog
from ..adapters.standalone.notify import make_notifier
from ..domain.access import AccessService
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


DbSession = Annotated[AsyncSession, Depends(db_session)]


def clock(c: ContainerDep) -> Clock:
    return c.clock


ClockDep = Annotated[Clock, Depends(clock)]


def session_store(c: ContainerDep, s: DbSession) -> SessionStore:
    return SessionStore(s, timedelta(days=c.settings.session_ttl_days))


def magic_links(c: ContainerDep, s: DbSession) -> MagicLinkStore:
    return MagicLinkStore(s, timedelta(minutes=c.settings.magic_link_minutes))


Sessions = Annotated[SessionStore, Depends(session_store)]
MagicLinks = Annotated[MagicLinkStore, Depends(magic_links)]


async def optional_user(request: Request, c: ContainerDep, sessions: Sessions) -> Principal | None:
    return await sessions.resolve(request.cookies.get(c.settings.session_cookie_name))


OptionalUser = Annotated[Principal | None, Depends(optional_user)]


async def current_user(user: OptionalUser) -> Principal:
    if user is None:
        raise NotAuthenticated("Sign in first", key="stax.error.sign_in_first")
    return user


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


async def tenant_scope(c: ContainerDep, user: CurrentUser) -> Scope:
    """Standalone: the whole household lives in Stax's one group, under one persona.

    The group is a real ``sane.tenants`` row. Once people are Sane users with
    memberships, this comes from ``sane_core.tenancy.get_tenant_scope`` instead.
    """
    return Scope(
        user_id=user.id,
        tenant_id=await c.group_id(),
        persona_id=c.settings.stax_persona_id,
    )


TenantScope = Annotated[Scope, Depends(tenant_scope)]


def audit_log(s: DbSession) -> AuditLog:
    return SqlAuditLog(s)


Audit = Annotated[AuditLog, Depends(audit_log)]


def notifier(c: ContainerDep, s: DbSession) -> Notifier:
    return c.notifier or make_notifier(c, s)


NotifierDep = Annotated[Notifier, Depends(notifier)]


def access_service(c: ContainerDep, s: DbSession) -> AccessService:
    return AccessService(SqlAccessRepository(s), c.policy)


Access = Annotated[AccessService, Depends(access_service)]
