"""Server-side sessions and magic-link tokens (Sane's auth model).

Raw tokens are ``secrets.token_hex(32)`` and only their SHA-256 is stored, so a
database leak does not leak live sessions.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.models import Principal
from .base import utcnow
from .common import principal_from_row
from .tables import MagicLinkRow, SessionRow, UserRow


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _aware(dt: datetime) -> datetime:
    # SQLite hands back naive datetimes; treat them as UTC.
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


class SessionStore:
    def __init__(self, session: AsyncSession, ttl: timedelta) -> None:
        self.s = session
        self.ttl = ttl

    async def create(
        self, user_id: str, *, user_agent: str | None = None, ip_address: str | None = None
    ) -> str:
        raw = secrets.token_hex(32)
        self.s.add(
            SessionRow(
                user_id=user_id,
                token_hash=hash_token(raw),
                expires_at=utcnow() + self.ttl,
                user_agent=(user_agent or "")[:500] or None,
                ip_address=ip_address,
            )
        )
        await self.s.flush()
        return raw

    async def resolve(self, raw: str | None) -> Principal | None:
        if not raw:
            return None
        stmt = (
            select(SessionRow, UserRow)
            .join(UserRow, UserRow.id == SessionRow.user_id)
            .where(SessionRow.token_hash == hash_token(raw))
        )
        found = (await self.s.execute(stmt)).first()
        if found is None:
            return None
        sess, user = found
        if _aware(sess.expires_at) <= utcnow() or user.deactivated_at is not None:
            return None
        return principal_from_row(user)

    async def revoke(self, raw: str | None) -> None:
        if raw:
            await self.s.execute(delete(SessionRow).where(SessionRow.token_hash == hash_token(raw)))


class MagicLinkStore:
    def __init__(self, session: AsyncSession, ttl: timedelta) -> None:
        self.s = session
        self.ttl = ttl

    async def issue(self, email: str) -> str:
        raw = secrets.token_hex(32)
        self.s.add(
            MagicLinkRow(email=email, token_hash=hash_token(raw), expires_at=utcnow() + self.ttl)
        )
        await self.s.flush()
        return raw

    async def issued_since(self, email: str, since: datetime) -> int:
        """How many links were issued to ``email`` at or after ``since``."""
        return (
            await self.s.scalar(
                select(func.count())
                .select_from(MagicLinkRow)
                .where(MagicLinkRow.email == email, MagicLinkRow.created_at >= since)
            )
            or 0
        )

    async def consume(self, raw: str | None) -> str | None:
        """Mark a token used and return its email, or None if bad/used/expired."""
        if not raw:
            return None
        row = (
            await self.s.scalars(
                select(MagicLinkRow).where(MagicLinkRow.token_hash == hash_token(raw))
            )
        ).first()
        if row is None or row.used_at is not None or _aware(row.expires_at) <= utcnow():
            return None
        row.used_at = utcnow()
        await self.s.flush()
        return row.email
