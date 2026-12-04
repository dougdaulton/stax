"""Stax's running costs, declared in pyproject.toml and served by Sane's costs plugin."""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator, Iterator
from decimal import Decimal

import pytest
from sane_core.database import Base, get_db
from sane_core.plugins import loader as plugin_loader
from sane_core.service_keys import ServiceKeyOwner, issue_service_key
from sane_plugin_costs import COSTS_READ, read_declaration
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.adapters.standalone.mail import LogMailer
from app.adapters.standalone.notify import LogNotifier
from app.api import create_app
from app.domain.clock import FixedClock

from .conftest import BACKEND, _fresh_postgres, client, make_settings

pytestmark = pytest.mark.anyio

URL = "/api/v1/plugins/costs"

# The services docs/Costs.md lists, in the same order.
DECLARED = [
    "Hosting",
    "Database",
    "Domain stax.team",
    "Email",
    "Assistant",
    "Push notifications",
    "Text messages",
    "Work-day weather",
    "Google sign-in",
]

# Every note says what kind of figure it is: an estimate, a free service, or
# one that rides on another line.
KINDS = ("Placeholder.", "Free", "Included in Hosting.")

# $3.00 hosting a month plus $51.48 a year for the domain.
MONTHLY = Decimal("3.00") + Decimal("51.48") / 12


def test_the_declaration_is_valid() -> None:
    # A bad declaration fails the plugin at boot (the app still starts), so
    # check the real file here.
    declaration = read_declaration(BACKEND / "pyproject.toml")
    assert [cost.name for cost in declaration.fixed] == DECLARED
    for cost in declaration.fixed:
        assert cost.currency == "USD"
        assert cost.note and cost.note.startswith(KINDS), cost.name
        # Only placeholders carry a price; everything else is $0.
        if cost.amount:
            assert cost.note.startswith("Placeholder."), cost.name
    assert sum(cost.monthly_amount for cost in declaration.fixed) == MONTHLY


@pytest.fixture
def sane_database_url() -> Iterator[str]:
    """A fresh Postgres database with Sane's tables (service keys live there).

    Stax's own tables haven't moved onto Sane yet, so the key store is set up
    on its own. Sane runs only on Postgres: skipped without TEST_POSTGRES_URL.
    """
    base = os.environ.get("TEST_POSTGRES_URL")
    if not base:
        pytest.skip("Sane's service keys need Postgres (TEST_POSTGRES_URL)")
    name = "stax_test_costs" + os.environ.get("TEST_DB_SUFFIX", "")
    url = _fresh_postgres(base, name)

    async def create_tables() -> None:
        engine = create_async_engine(url, poolclass=NullPool)
        async with engine.begin() as conn:
            await conn.execute(text("CREATE SCHEMA IF NOT EXISTS sane"))
            await conn.run_sync(Base.metadata.create_all)
        await engine.dispose()

    async def drop_database() -> None:
        engine = create_async_engine(base, isolation_level="AUTOCOMMIT", poolclass=NullPool)
        async with engine.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        await engine.dispose()

    asyncio.run(create_tables())
    try:
        yield url
    finally:
        asyncio.run(drop_database())


async def test_the_costs_plugin_serves_staxs_costs(tmp_path, sane_database_url) -> None:
    # Pinned in [tool.sane.plugins], so the plugin host loaded it and mounted its route.
    status = plugin_loader.get_status("costs")
    assert status is not None and status.state.value == "loaded", status

    # The costs route never reads Stax's own tables, so its database stays empty.
    stax_url = f"sqlite+aiosqlite:///{tmp_path / 'stax.db'}"
    application = create_app(
        make_settings(stax_url), clock=FixedClock(), mailer=LogMailer(), notifier=LogNotifier()
    )

    engine = create_async_engine(sane_database_url, poolclass=NullPool)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def db() -> AsyncIterator[AsyncSession]:
        async with sessions() as session:
            yield session
            await session.commit()

    application.dependency_overrides[get_db] = db
    try:
        async with sessions() as session:
            # Each reader gets its own app-owned key (here: Helm's).
            issued = await issue_service_key(
                session,
                owner=ServiceKeyOwner.app("helm"),
                name="Helm reads Stax's costs",
                permissions=[COSTS_READ],
            )
            await session.commit()

        async with client(application) as c:
            # No key, or a wrong one, is refused.
            assert (await c.get(URL)).status_code == 401
            wrong = {"Authorization": "Bearer sane_not-a-real-key"}
            assert (await c.get(URL, headers=wrong)).status_code == 401
            r = await c.get(URL, headers={"Authorization": f"Bearer {issued.raw_key}"})
    finally:
        application.dependency_overrides.pop(get_db, None)
        await engine.dispose()
        await application.state.container.close()

    assert r.status_code == 200, r.text
    body = r.json()
    assert [cost["name"] for cost in body["fixed"]] == DECLARED
    assert {cost["currency"] for cost in body["fixed"]} == {"USD"}
    # $3.00 + $51.48 / 12 = $7.29.
    assert Decimal(body["monthly_totals"]["USD"]) == Decimal("7.29") == MONTHLY
    assistant = next(cost for cost in body["fixed"] if cost["name"] == "Assistant")
    assert assistant["provider"] == "Anthropic API" and assistant["amount"] == "0"
    domain = next(cost for cost in body["fixed"] if cost["name"] == "Domain stax.team")
    assert domain["period"] == "yearly" and domain["monthly_amount"] == "4.29"
