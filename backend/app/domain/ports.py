"""Ports every domain shares: what the core asks the outside world for.

Each is a ``Protocol``. ``adapters/standalone`` and ``adapters/sql`` implement
them today; a Sane adapter set implements them at migration time. Ports that
only one domain needs live in that domain's module (``domain/tasks.py`` etc.).
"""

from __future__ import annotations

from typing import Any, Protocol

from .models import Scope


class AuditLog(Protocol):
    async def record(
        self,
        scope: Scope,
        action: str,
        entity: str,
        entity_id: str | None,
        meta: dict[str, Any] | None = None,
    ) -> None:
        """Append an audit row for ``scope.user_id``. Never put tokens or secrets in meta."""
        ...


class Mailer(Protocol):
    async def send(self, *, to: str, subject: str, html: str) -> None: ...


class Notifier(Protocol):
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
        """Tell one person something (push, iMessage, email per their preference).

        ``url`` is a path in the app ("/jobs/123"). ``email_html`` replaces the
        default email body when the message goes by email. Best effort: never
        raises, so a failed notification never fails the action.
        """
        ...
