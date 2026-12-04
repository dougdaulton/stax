"""Notifications: the real push / iMessage / email fan-out, and ``LogNotifier`` for tests.

``make_notifier`` wires ``domain.notify.FanOutNotifier`` for one request: its
database work (recipient, badge count, pruning dead push subscriptions) runs
in the request's session, and each channel is on only when configured.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.models import Scope
from ...domain.notify import FanOutNotifier
from ...domain.ports import Notifier
from ..sql.notify import SqlNotifyRepository
from .bluebubbles import BlueBubblesSender
from .push import WebPushSender

if TYPE_CHECKING:
    from ...api.container import Container

log = logging.getLogger("stax.notify")


class LogNotifier:
    """Records notifications instead of sending them (tests, development)."""

    def __init__(self) -> None:
        self.sent: list[dict[str, str | None]] = []

    async def notify(
        self,
        scope: Scope,
        user_id: str,
        *,
        title: str,
        body: str,
        url: str | None = None,
        email_html: str | None = None,
    ) -> None:
        self.sent.append({"user_id": user_id, "title": title, "body": body, "url": url})
        log.info("[notify:dev] to=%s %s: %s (%s)", user_id, title, body, url)


def make_notifier(container: Container, session: AsyncSession) -> Notifier:
    """The per-request notifier: push when VAPID is set, iMessage when BlueBubbles is."""
    s = container.settings
    push = (
        WebPushSender(
            container.http,
            private_key=s.vapid_private_key,  # type: ignore[arg-type]
            subject=s.vapid_subject,  # type: ignore[arg-type]
            clock=container.clock,
        )
        if s.push_enabled
        else None
    )
    text = (
        BlueBubblesSender(
            container.http,
            url=s.bluebubbles_url,
            password=s.bluebubbles_password,
            group_guid=s.bluebubbles_group_guid,
        )
        if s.bluebubbles_url and s.bluebubbles_password
        else None
    )
    return FanOutNotifier(
        SqlNotifyRepository(session),
        push=push,
        text=text,
        mailer=container.mailer,
        public_url=s.public_url,
    )
