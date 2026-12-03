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

import pytest
from alembic.config import Config

from alembic import command

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def migrate(url: str, revision: str = "head") -> None:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["url"] = url
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, revision)


def _postgres_params() -> list:
    params = [pytest.param("sqlite", id="sqlite")]
    if os.environ.get("TEST_POSTGRES_URL"):
        params.append(pytest.param("postgres", id="postgres"))
    return params


@pytest.fixture(params=_postgres_params())
def database_url(request, tmp_path) -> str:
    """A freshly migrated database: SQLite always, Postgres when TEST_POSTGRES_URL is set."""
    if request.param == "sqlite":
        url = f"sqlite+aiosqlite:///{tmp_path / 'stax.db'}"
    else:
        url = _fresh_postgres(
            os.environ["TEST_POSTGRES_URL"], "stax_test" + os.environ.get("TEST_DB_SUFFIX", "")
        )
    migrate(url)
    return url


def _fresh_postgres(base_url: str, name: str) -> str:
    """Drop and recreate ``name`` on the server in ``base_url``; return its URL."""
    import asyncio

    from sqlalchemy import text
    from sqlalchemy.engine import make_url
    from sqlalchemy.ext.asyncio import create_async_engine

    async def reset() -> None:
        engine = create_async_engine(base_url, isolation_level="AUTOCOMMIT")
        async with engine.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
            await conn.execute(text(f'CREATE DATABASE "{name}"'))
        await engine.dispose()

    asyncio.run(reset())
    return make_url(base_url).set(database=name).render_as_string(hide_password=False)


# ---------------------------------------------------------------- API fixtures
# Shared by every domain's tests: a real migrated database (SQLite, and Postgres
# when TEST_POSTGRES_URL is set), a fixed clock, and people signed in by role.

import httpx  # noqa: E402

from app.adapters.sql.auth_store import SessionStore  # noqa: E402
from app.adapters.sql.tables import UserRow  # noqa: E402
from app.adapters.standalone.mail import LogMailer  # noqa: E402
from app.adapters.standalone.notify import LogNotifier  # noqa: E402
from app.api import create_app  # noqa: E402
from app.config import Settings  # noqa: E402
from app.domain.clock import FixedClock  # noqa: E402
from app.domain.models import Scope  # noqa: E402

TENANT, PERSONA = "local", "default"


def make_settings(url: str, **kw) -> Settings:
    base = dict(database_url=url, auth_url="http://testserver", auth_secret="test")
    base.update(kw)
    return Settings(_env_file=None, **base)


@pytest.fixture
async def app(database_url):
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
    """Make people and sign them in, straight through the database."""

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

    async def client_for(self, user_id: str) -> httpx.AsyncClient:
        from datetime import timedelta

        async with tx(self.app) as s:
            token = await SessionStore(s, timedelta(days=1)).create(user_id)
        c = client(self.app)
        c.cookies.set("sane_session", token)
        return c

    def scope(self, user_id: str) -> Scope:
        return Scope(user_id=user_id, tenant_id=TENANT, persona_id=PERSONA)


@pytest.fixture
def household(app) -> Household:
    return Household(app)
