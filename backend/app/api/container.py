"""Wires adapters to the core once per process; per-request services come from deps."""

from __future__ import annotations

from dataclasses import dataclass, field

import httpx

from ..adapters.sql.database import Database
from ..adapters.sql.groups import ensure_group
from ..adapters.standalone.mail import LogMailer, ResendMailer
from ..adapters.standalone.notify import LogNotifier
from ..config import Settings
from ..domain.access import AccessPolicy
from ..domain.clock import Clock, SystemClock
from ..domain.ports import Mailer, Notifier
from .ratelimit import SlidingWindowLimiter


@dataclass
class Container:
    settings: Settings
    db: Database
    http: httpx.AsyncClient
    clock: Clock
    mailer: Mailer
    # Push / iMessage / email per person. Built per request in deps (it needs the
    # database), unless a test overrides it here.
    notifier: Notifier | None
    policy: AccessPolicy
    signin_ip_limiter: SlidingWindowLimiter
    _group_id: str | None = field(default=None, init=False)

    @classmethod
    def build(cls, settings: Settings, **overrides: object) -> Container:
        http = httpx.AsyncClient(
            timeout=httpx.Timeout(15.0), headers={"User-Agent": settings.http_user_agent}
        )
        mailer: Mailer = (
            ResendMailer(http, settings.resend_api_key, settings.email_from)
            if settings.resend_api_key
            else LogMailer()
        )
        parts: dict[str, object] = dict(
            settings=settings,
            db=Database(settings.database_url),
            http=http,
            clock=SystemClock(settings.stax_timezone),
            mailer=mailer,
            notifier=None,
            signin_ip_limiter=SlidingWindowLimiter(
                settings.magic_link_max_per_ip, settings.magic_link_window_minutes * 60
            ),
            policy=AccessPolicy(owner_email=settings.owner_email),
        )
        parts.update(overrides)
        return cls(**parts)  # type: ignore[arg-type]

    async def group_id(self) -> str:
        """The id of the household's group in ``sane.tenants``, made on first use."""
        if self._group_id is None:
            async for s in self.db.session():
                self._group_id = await ensure_group(
                    s, self.settings.stax_group, self.settings.stax_group_name
                )
        assert self._group_id is not None
        return self._group_id

    async def close(self) -> None:
        await self.http.aclose()
        await self.db.dispose()


__all__ = ["Container", "LogNotifier"]
