"""Telling people things: Web Push, iMessage, email, and the badge count push carries.

Ported from the old ``lib/notify.ts`` and ``lib/badge.ts``. The channel rule:

1. Always try push to every browser the person subscribed, with their current
   badge count so an installed app's icon updates while it is closed. A
   subscription the push service says is gone (404/410) is deleted.
2. Text them (iMessage via BlueBubbles) when their preference is ``sms`` or
   ``both``, they have a phone, and a BlueBubbles server is configured.
3. Email them when neither push nor text reached them, or when their
   preference is ``email`` or ``both``, and they have an address.

A notification is a side effect of an action that already happened, so
``FanOutNotifier.notify`` never raises.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from .emails import notification_email
from .models import NotifyPref, Principal, Role, Scope
from .ports import Mailer

log = logging.getLogger("stax.notify")

DEFAULT_URL = "/dashboard"

PushOutcome = Literal["sent", "gone", "failed"]


@dataclass(frozen=True)
class BadgeCounts:
    """What needs this person's attention.

    A worker: jobs assigned to them not yet started, plus unread comments from
    others on their jobs. An admin: finished jobs waiting for review, plus
    unread comments from non-admins anywhere.
    """

    count: int
    new_jobs: int
    unread: int

    @classmethod
    def of(cls, new_jobs: int, unread: int) -> BadgeCounts:
        return cls(count=new_jobs + unread, new_jobs=new_jobs, unread=unread)


@dataclass(frozen=True)
class Recipient:
    id: str
    email: str | None
    phone: str | None
    notify_pref: NotifyPref
    role: Role


@dataclass(frozen=True)
class PushSubscription:
    id: str
    endpoint: str
    p256dh: str
    auth: str


# ---------------------------------------------------------------- ports


class BadgeRepository(Protocol):
    async def worker_counts(self, scope: Scope, user_id: str) -> BadgeCounts: ...

    async def admin_counts(self, scope: Scope) -> BadgeCounts: ...


class NotifyRepository(BadgeRepository, Protocol):
    async def recipient(self, user_id: str) -> Recipient | None: ...

    async def push_subscriptions(self, user_id: str) -> list[PushSubscription]: ...

    async def remove_push_subscription(self, sub_id: str) -> None: ...


class PushSender(Protocol):
    async def send(self, sub: PushSubscription, payload: dict[str, Any]) -> PushOutcome:
        """Deliver one encrypted message. ``gone`` means the browser unsubscribed."""
        ...


class TextSender(Protocol):
    async def send_text(self, phone: str, text: str) -> bool:
        """Send an iMessage/SMS. True if the server accepted it. Never raises."""
        ...


class PushRegistry(Protocol):
    async def save(self, user_id: str, endpoint: str, p256dh: str, auth: str) -> None:
        """Upsert by endpoint: a browser that re-subscribes reuses its row."""
        ...

    async def remove(self, user_id: str, endpoint: str) -> None:
        """Only this person's own subscription."""
        ...


# ---------------------------------------------------------------- rules


async def badge_counts(repo: BadgeRepository, scope: Scope, user: Principal) -> BadgeCounts:
    if user.is_admin:
        return await repo.admin_counts(scope)
    return await repo.worker_counts(scope, user.id)


def wants_text(pref: NotifyPref) -> bool:
    return pref in ("sms", "both")


def wants_email(pref: NotifyPref) -> bool:
    return pref in ("email", "both")


class FanOutNotifier:
    """The real ``Notifier``: push, then text, then email, per the person's preference."""

    def __init__(
        self,
        repo: NotifyRepository,
        *,
        push: PushSender | None,
        text: TextSender | None,
        mailer: Mailer | None,
        public_url: str,
    ) -> None:
        self.repo = repo
        self.push = push
        self.text = text
        self.mailer = mailer
        self.public_url = public_url.rstrip("/")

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
        try:
            await self._notify(scope, user_id, title, body, url, email_html)
        except Exception:  # noqa: BLE001 - a notification never fails the action
            log.exception("notify failed")

    async def _notify(
        self,
        scope: Scope,
        user_id: str,
        title: str,
        body: str,
        url: str | None,
        email_html: str | None,
    ) -> None:
        person = await self.repo.recipient(user_id)
        if person is None:
            return
        link = f"{self.public_url}{url or DEFAULT_URL}"

        pushed = await self._push(scope, person, title, body, url)

        texted = False
        if wants_text(person.notify_pref) and person.phone and self.text is not None:
            texted = await self.text.send_text(person.phone, f"{title}\n{body}\n{link}")

        if ((pushed == 0 and not texted) or wants_email(person.notify_pref)) and person.email:
            if self.mailer is None:
                return
            try:
                await self.mailer.send(
                    to=person.email,
                    subject=title,
                    html=email_html or notification_email(body, link),
                )
            except Exception:  # noqa: BLE001
                log.warning("notification email failed", exc_info=True)

    async def _push(
        self, scope: Scope, person: Recipient, title: str, body: str, url: str | None
    ) -> int:
        """How many of the person's browsers took the message."""
        if self.push is None:
            return 0
        try:
            counts = await badge_counts(
                self.repo,
                scope,
                Principal(
                    id=person.id, email=person.email, name=None, image=None, role=person.role
                ),
            )
            payload: dict[str, Any] = {"title": title, "body": body, "badge": counts.count}
            if url:
                payload["url"] = url
            sent = 0
            for sub in await self.repo.push_subscriptions(person.id):
                outcome = await self.push.send(sub, payload)
                if outcome == "sent":
                    sent += 1
                elif outcome == "gone":
                    await self.repo.remove_push_subscription(sub.id)
            return sent
        except Exception:  # noqa: BLE001 - fall through to text and email
            log.warning("push failed", exc_info=True)
            return 0
