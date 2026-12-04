"""Time, as a port: "today" is the household's calendar day, not the server's."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Protocol
from zoneinfo import ZoneInfo


def _utc(at: datetime) -> datetime:
    """SQLite hands back naive datetimes; every stored time is UTC."""
    return at if at.tzinfo is not None else at.replace(tzinfo=UTC)


class Clock(Protocol):
    def now(self) -> datetime:
        """An aware UTC datetime."""
        ...

    def today(self) -> date:
        """Today's date where the household lives (STAX_TIMEZONE)."""
        ...

    def local_date(self, at: datetime) -> date:
        """The household's calendar day at the moment ``at``."""
        ...


@dataclass(frozen=True)
class SystemClock:
    timezone: str = "UTC"

    def now(self) -> datetime:
        return datetime.now(UTC)

    def today(self) -> date:
        return datetime.now(ZoneInfo(self.timezone)).date()

    def local_date(self, at: datetime) -> date:
        return _utc(at).astimezone(ZoneInfo(self.timezone)).date()


@dataclass
class FixedClock:
    """For tests: a clock that only moves when told to."""

    at: datetime = field(default_factory=lambda: datetime(2026, 7, 15, 17, 0, tzinfo=UTC))
    timezone: str = "UTC"

    def now(self) -> datetime:
        return self.at

    def today(self) -> date:
        return self.at.astimezone(ZoneInfo(self.timezone)).date()

    def local_date(self, at: datetime) -> date:
        return _utc(at).astimezone(ZoneInfo(self.timezone)).date()
