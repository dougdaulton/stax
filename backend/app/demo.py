"""Demo housekeeping by hand: ``python -m app.demo reset``.

Puts the demo back to its starting data now, instead of waiting for the
nightly reset. Only for a demo database (``DEMO=1``); see docs/DEMO.md.
"""

from __future__ import annotations

import asyncio
import sys

from .adapters.sql.database import Database
from .adapters.sql.demo_reset import reset_demo
from .adapters.sql.groups import ensure_group
from .config import get_settings
from .domain.clock import SystemClock


async def _reset() -> None:
    settings = get_settings()
    if not settings.demo:
        raise SystemExit("DEMO is not set: this only resets a demo database")
    db = Database(settings.database_url)
    try:
        async for s in db.session():
            group_id = await ensure_group(s, settings.stax_group, settings.stax_group_name)
            await reset_demo(
                s,
                tenant_id=group_id,
                persona_id=settings.stax_persona_id,
                clock=SystemClock(settings.stax_timezone),
                uploads_dir=settings.uploads_dir,
            )
    finally:
        await db.dispose()
    print("Demo reset to its starting data.")


def main(argv: list[str]) -> None:
    if argv != ["reset"]:
        raise SystemExit("usage: python -m app.demo reset")
    asyncio.run(_reset())


if __name__ == "__main__":
    main(sys.argv[1:])
