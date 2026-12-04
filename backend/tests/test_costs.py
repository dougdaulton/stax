"""Stax's running costs, declared in pyproject.toml and served by Sane's costs plugin."""

from __future__ import annotations

from collections.abc import AsyncIterator
from decimal import Decimal

import pytest
from sane_core.database import get_db
from sane_core.plugins import loader as plugin_loader
from sane_core.service_keys import ServiceKeyOwner, issue_service_key
from sane_plugin_costs import COSTS_READ, read_declaration
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.adapters.standalone.mail import LogMailer
from app.adapters.standalone.notify import LogNotifier
from app.api import create_app
from app.domain.clock import FixedClock

from .conftest import BACKEND, client, make_settings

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


async def test_the_costs_plugin_serves_staxs_costs(database_url) -> None:
    # Pinned in [tool.sane.plugins], so the plugin host loaded it and mounted its route.
    status = plugin_loader.get_status("costs")
    assert status is not None and status.state.value == "loaded", status

    application = create_app(
        make_settings(database_url), clock=FixedClock(), mailer=LogMailer(), notifier=LogNotifier()
    )

    engine = create_async_engine(database_url, poolclass=NullPool)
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
