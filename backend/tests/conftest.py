from __future__ import annotations

import os
from pathlib import Path

# The app boots on sane-core, which validates its own settings when app.main is
# imported. conftest runs before any test module, so set test-only values here.
os.environ.setdefault("ENV", "test")
os.environ.setdefault("SECRET_KEY", "test-secret-" + "0" * 40)
# A Fernet key (32 url-safe base64 bytes), test-only.
os.environ.setdefault("CONNECTIONS_MASTER_KEY", "dGVzdC1vbmx5LWNvbm5lY3Rpb25zLWtleS0wMDAwMDA=")
# No background loops under test.
os.environ.setdefault("REGISTRY_HEALTH_INTERVAL_SECONDS", "0")
os.environ.setdefault("I18N_OVERRIDES_REFRESH_SECONDS", "0")

import asyncio
import contextlib
from collections.abc import Iterator

import pytest
from sane_core.config import get_settings as sane_settings
from sane_core.migrations import upgrade_database
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

BACKEND = Path(__file__).resolve().parents[1]

needs_postgres = pytest.mark.skipif(
    not os.environ.get("TEST_POSTGRES_URL"), reason="set TEST_POSTGRES_URL to run"
)

# The household's group (slug "stax", the STAX_GROUP default, so the app finds
# it) and a second household, both rows in sane.tenants. Fixed ids keep the
# tests' scopes plain constants.
TENANT, PERSONA = "00000000-0000-7000-8000-000000000001", "default"
OTHER_TENANT = "00000000-0000-7000-8000-000000000002"
GROUPS = {TENANT: "stax", OTHER_TENANT: "elsewhere"}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@contextlib.contextmanager
def _database_url(url: str) -> Iterator[None]:
    """Point Sane's settings (and Stax's) at ``url`` for the duration."""
    before = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    sane_settings.cache_clear()
    try:
        yield
    finally:
        if before is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = before
        sane_settings.cache_clear()


def migrate(url: str) -> None:
    """The deploy step: Sane's track to head, then Stax's (sane_core.cli db upgrade)."""
    with _database_url(url):
        upgrade_database(BACKEND / "alembic.ini")


def scratch_db_name(name: str) -> str:
    """``name`` plus ``TEST_DB_SUFFIX``, so test runs can share one server."""
    return name + os.environ.get("TEST_DB_SUFFIX", "")


@pytest.fixture
def database_url() -> str:
    """A freshly migrated Postgres database with the two test groups (Sane has no SQLite)."""
    base = os.environ.get("TEST_POSTGRES_URL")
    if not base:
        pytest.skip("set TEST_POSTGRES_URL to run")
    url = fresh_postgres(base, scratch_db_name("stax_test"))
    migrate(url)
    asyncio.run(_add_groups(url))
    return url


async def _add_groups(url: str) -> None:
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        for group_id, slug in GROUPS.items():
            await conn.execute(
                text(
                    "INSERT INTO sane.tenants (id, slug, display_name, created_at, updated_at) "
                    "VALUES (:id, :slug, :slug, now(), now())"
                ),
                {"id": group_id, "slug": slug},
            )
    await engine.dispose()


def fresh_postgres(base_url: str, name: str) -> str:
    """Drop and recreate ``name`` on the server in ``base_url``; return its URL."""

    async def reset() -> None:
        engine = create_async_engine(base_url, isolation_level="AUTOCOMMIT")
        async with engine.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
            await conn.execute(text(f'CREATE DATABASE "{name}"'))
        await engine.dispose()

    asyncio.run(reset())
    return make_url(base_url).set(database=name).render_as_string(hide_password=False)


# ---------------------------------------------------------------- API fixtures
# Shared by every domain's tests: a real migrated Postgres database, a fixed
# clock, and people signed in by role.

import httpx  # noqa: E402
from sane_core.auth.service import create_session, create_user  # noqa: E402
from sane_core.database import reset_engine  # noqa: E402

from app.adapters.sql.tables import UserRow  # noqa: E402
from app.adapters.standalone.mail import LogMailer  # noqa: E402
from app.adapters.standalone.notify import LogNotifier  # noqa: E402
from app.api import create_app  # noqa: E402
from app.config import Settings  # noqa: E402
from app.domain.clock import FixedClock  # noqa: E402
from app.domain.models import Scope  # noqa: E402


def make_settings(url: str, **kw) -> Settings:
    base = dict(database_url=url, auth_url="http://testserver", auth_secret="test")
    base.update(kw)
    return Settings(_env_file=None, **base)


@pytest.fixture
async def sane_database(monkeypatch, database_url):
    """Point Sane's own settings and engine (its /api/v1/auth routes) at the test database."""
    monkeypatch.setenv("DATABASE_URL", database_url)
    sane_settings.cache_clear()
    await reset_engine()
    yield database_url
    await reset_engine()
    sane_settings.cache_clear()


@pytest.fixture
async def app(sane_database, database_url):
    """The API over a fresh database. ``app.state.container`` has the fakes:
    ``.clock`` (FixedClock, 2026-07-15 17:00 UTC), ``.mailer`` (LogMailer, ``.sent``),
    ``.notifier`` (LogNotifier, ``.sent``)."""
    application = create_app(
        make_settings(database_url, owner_email="owner@example.com"),
        clock=FixedClock(),
        mailer=LogMailer(),
        notifier=LogNotifier(),
    )
    yield application
    await application.state.container.close()


def client(application) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=application),
        base_url="http://testserver",
        follow_redirects=False,
    )


from contextlib import asynccontextmanager  # noqa: E402


@asynccontextmanager
async def tx(application):
    """One committed unit of work against the app's database (tests only)."""
    async with application.state.container.db.sessionmaker() as s:
        yield s
        await s.commit()


class Household:
    """Make people and sign them in, straight through the database.

    Signing in is what a finished Sane sign-in leaves: a Sane account with a
    proved email, and a Sane session for it. The person is linked to the
    account on their first request, as a real first visit does.
    """

    def __init__(self, application) -> None:
        self.app = application
        self.db = application.state.container.db

    async def person(
        self, name: str, role: str = "member", email: str | None = None, **fields
    ) -> str:
        async with tx(self.app) as s:
            row = UserRow(
                name=name,
                email=email or f"{name.lower().replace(' ', '.')}@example.com",
                role=role,
                email_verified=self.app.state.container.clock.now(),
                **fields,
            )
            s.add(row)
            await s.flush()
            user_id = row.id
        return user_id

    async def account_for(self, user_id: str) -> str:
        """The person's Sane account (made, with a proved email, the first time)."""
        async with tx(self.app) as s:
            person = await s.get(UserRow, user_id)
            assert person is not None and person.email, "only a person with an email signs in"
            if person.account_id is None:
                person.account_id = (
                    await create_user(s, email=person.email, email_verified=True)
                ).id
            return person.account_id

    async def session_for_account(self, account_id: str) -> httpx.AsyncClient:
        from sane_core.auth.models import User

        async with tx(self.app) as s:
            account = await s.get(User, account_id)
            assert account is not None
            _session, token = await create_session(s, user=account)
        c = client(self.app)
        c.cookies.set("sane_session", token)
        return c

    async def client_for(self, user_id: str) -> httpx.AsyncClient:
        return await self.session_for_account(await self.account_for(user_id))

    def scope(self, user_id: str) -> Scope:
        return Scope(user_id=user_id, tenant_id=TENANT, persona_id=PERSONA)


@pytest.fixture
def household(app) -> Household:
    return Household(app)


# ------------------------------------------------- signing in through Sane


class Outbox:
    """Sane's emailed-link sender, swapped for one that keeps the links."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    async def send(self, to: str, link: str) -> None:
        self.sent.append((to, link))

    def token_for(self, email: str) -> str | None:
        from urllib.parse import parse_qs, urlsplit

        links = [link for to, link in self.sent if to == email.strip().lower()]
        if not links:
            return None
        return parse_qs(urlsplit(links[-1]).query)["token"][0]


@pytest.fixture
def outbox(monkeypatch) -> Outbox:
    from sane_core.plugins.builtin.oauth_connect import magic_link as sane_magic_link
    from sane_core.security.ratelimit import reset_rate_limits

    reset_rate_limits()
    sane_magic_link.reset_rate_limiters()
    box = Outbox()
    monkeypatch.setattr(sane_magic_link, "get_magic_link_provider", lambda _settings: box)
    return box


async def email_sign_in(c: httpx.AsyncClient, outbox: Outbox, email: str) -> httpx.Response:
    """Sign in with Sane's emailed link, as the login page does."""
    r = await c.post("/api/v1/auth/magic-link/request", json={"email": email})
    assert r.status_code == 202, r.text
    token = outbox.token_for(email)
    assert token, f"no link sent to {email}"
    return await c.post("/api/v1/auth/magic-link/verify", json={"token": token})
