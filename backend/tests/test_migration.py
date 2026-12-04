"""0001 against the Postgres schema the Next.js app built with drizzle-kit."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import command

from .conftest import BACKEND, _fresh_postgres, migrate

pytestmark = pytest.mark.skipif(
    not os.environ.get("TEST_POSTGRES_URL"), reason="set TEST_POSTGRES_URL to run"
)

FIXTURES = Path(__file__).parent / "fixtures"


def _load_legacy(url: str) -> None:
    import asyncpg

    async def go() -> None:
        u = make_url(url)
        conn = await asyncpg.connect(
            user=u.username, password=u.password, host=u.host, port=u.port, database=u.database
        )
        try:
            # Simple-query protocol: whole files, as psql would run them.
            await conn.execute((FIXTURES / "drizzle_schema.sql").read_text())
            await conn.execute((FIXTURES / "drizzle_data.sql").read_text())
        finally:
            await conn.close()

    asyncio.run(go())


def _query(url: str, *sql: str) -> list:
    async def go() -> list:
        engine = create_async_engine(url)
        out = []
        async with engine.connect() as conn:
            for stmt in sql:
                out.append((await conn.execute(text(stmt))).fetchall())
        await engine.dispose()
        return out

    return asyncio.run(go())


@pytest.fixture(scope="module")
def legacy_url() -> str:
    url = _fresh_postgres(
        os.environ["TEST_POSTGRES_URL"], "stax_legacy_test" + os.environ.get("TEST_DB_SUFFIX", "")
    )
    _load_legacy(url)
    migrate(url)
    return url


def test_conversion_matches_the_models(legacy_url):
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["url"] = legacy_url
    cfg.attributes["configure_logger"] = False
    command.check(cfg)  # raises if the converted schema differs from the models


def test_conversion_keeps_the_data(legacy_url):
    users, tasks, types, scope, pay, msg = _query(
        legacy_url,
        "SELECT id, role, notify_pref, payment_method, email_verified, created_at "
        "FROM users ORDER BY id",
        "SELECT id, kind, priority, status, days_of_week, photo_urls, project_id, "
        "created_at, tenant_id, persona_id FROM tasks ORDER BY id",
        "SELECT typname FROM pg_type WHERE typtype = 'e'",
        "SELECT DISTINCT tenant_id, persona_id FROM teams",
        "SELECT method, status, covers_task_ids FROM payments",
        "SELECT role, proposal FROM ai_messages",
    )
    by_id = {u.id: u for u in users}
    assert by_id["u-admin"].role == "admin"
    assert by_id["u-new"].role == "captain"
    assert by_id["u-kid"].payment_method == "venmo"
    # Signed in before (had an Auth.js account) -> verified; never signed in -> pending.
    assert by_id["u-admin"].email_verified is not None
    assert by_id["u-kid"].email_verified is not None
    assert by_id["u-new"].email_verified is None
    assert by_id["u-admin"].created_at.tzinfo is not None
    assert by_id["u-admin"].created_at.hour == 8  # naive values were read as UTC

    k1 = tasks[0]
    assert (k1.kind, k1.priority, k1.status) == ("chore", "p1", "done")
    assert k1.days_of_week == [1, 3] and k1.photo_urls == ["/a.jpg"]
    assert k1.project_id == "p-day"
    assert (k1.tenant_id, k1.persona_id) == ("local", "default")
    assert types == []
    assert scope == [("local", "default")]
    assert pay[0].method == "venmo" and pay[0].covers_task_ids == ["k-1"]
    assert msg[0].role == "assistant" and msg[0].proposal == [{"title": "Rake"}]


def test_converted_constraints_still_hold(legacy_url):
    async def go() -> str:
        engine = create_async_engine(legacy_url)
        try:
            async with engine.begin() as conn:
                await conn.execute(text("UPDATE tasks SET status = 'nope' WHERE id = 'k-1'"))
        except Exception as exc:  # noqa: BLE001
            return type(exc).__name__
        finally:
            await engine.dispose()
        return "accepted"

    assert asyncio.run(go()) == "IntegrityError"
