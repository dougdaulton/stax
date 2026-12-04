"""Put the public demo back the way it started, every night (DEMO=1 only).

Anyone can sign in to the demo as its admin, so by evening it can hold
whatever visitors typed. ``reset_demo`` empties the demo database and seeds the
fictional household again, with dates relative to today, and clears uploaded
photos. The API runs it once a day at ``DEMO_RESET_AT`` (household time) while
``DEMO=1``; ``python -m app.demo reset`` runs it by hand.

It refuses to touch a database that wasn't seeded as a demo (no
``demo_seeded`` setting), so pointing it at a real household's database by
mistake does nothing.
"""

from __future__ import annotations

import asyncio
import logging
import shutil
from collections.abc import Awaitable, Callable
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.clock import Clock
from .base import Base
from .demo_seed import DEMO_SEEDED_KEY, seed_demo
from .tables import SettingRow

log = logging.getLogger("stax.demo")

DEMO_RESET_ON_KEY = "demo_reset_on"


class NotADemoDatabase(RuntimeError):
    """The database has no demo marker: it may be a real household's."""


async def reset_demo(
    s: AsyncSession,
    *,
    tenant_id: str,
    persona_id: str,
    clock: Clock,
    uploads_dir: str | Path | None = None,
) -> None:
    """Empty every table, seed the demo household again, and clear uploads."""
    if await s.get(SettingRow, DEMO_SEEDED_KEY) is None:
        raise NotADemoDatabase("No demo_seeded setting: refusing to wipe this database")
    for table in reversed(Base.metadata.sorted_tables):
        await s.execute(delete(table))
    # The deletes went straight to SQL; drop the stale objects so the seeder
    # doesn't find the old marker and skip.
    s.expunge_all()
    await seed_demo(s, tenant_id=tenant_id, persona_id=persona_id, clock=clock)
    s.add(
        SettingRow(key=DEMO_RESET_ON_KEY, value=clock.today().isoformat(), updated_at=clock.now())
    )
    await s.flush()
    if uploads_dir is not None:
        clear_uploads(Path(uploads_dir))


def clear_uploads(root: Path) -> None:
    """Remove everything under the uploads folder, keeping the folder itself."""
    if not root.is_dir():
        return
    for child in root.iterdir():
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()


def parse_reset_at(value: str) -> time | None:
    """``"04:00"`` -> 04:00; empty -> None (no nightly reset)."""
    value = value.strip()
    if not value:
        return None
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


def next_reset(now: datetime, at: time, timezone: str) -> datetime:
    """The next ``at`` o'clock in the household's time zone, strictly after ``now`` (UTC)."""
    tz = ZoneInfo(timezone)
    local = now.astimezone(tz)
    candidate = datetime.combine(local.date(), at, tzinfo=tz)
    if candidate <= local:
        candidate = datetime.combine(local.date() + timedelta(days=1), at, tzinfo=tz)
    return candidate.astimezone(now.tzinfo)


async def nightly_resets(
    run_reset: Callable[[], Awaitable[None]],
    *,
    clock: Clock,
    at: time,
    timezone: str,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> None:
    """Sleep until each reset time and run ``run_reset()``; a failure waits for the next night."""
    while True:
        now = clock.now()
        wait = (next_reset(now, at, timezone) - now).total_seconds()
        await sleep(wait)
        try:
            await run_reset()
            log.info("demo reset to its starting data")
        except Exception:  # noqa: BLE001 - keep the loop alive; the next night tries again
            log.exception("demo reset failed")
