"""Stax's tables on Sane: the stax schema, the household's group, UUIDv7 ids."""

from __future__ import annotations

import asyncio
import os
import uuid

import pytest
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import command
from app.adapters.sql.base import Base
from app.adapters.sql.database import Database
from app.adapters.sql.groups import ensure_group, find_group
from app.adapters.sql.tables import ListRow, TaskRow, UserRow

from .conftest import BACKEND, TENANT, fresh_postgres, migrate, needs_postgres, scratch_db_name

pytestmark = needs_postgres


def test_household_is_one_sane_group_and_rows_point_at_it(database_url):
    async def go() -> None:
        db = Database(database_url)
        try:
            async for s in db.session():
                assert await find_group(s, "new-household") is None
                first = await ensure_group(s, "new-household", "New household")
            async for s in db.session():
                assert await ensure_group(s, "new-household", "New household") == first
                count = await s.scalar(
                    text("SELECT count(*) FROM sane.tenants WHERE slug = 'new-household'")
                )
                assert count == 1

            async for s in db.session():
                user = UserRow(email="pat@example.com", role="admin")
                s.add(user)
                await s.flush()
                lst = ListRow(
                    name="Master", type="master", owner_user_id=user.id,
                    tenant_id=first, persona_id="default",
                )  # fmt: skip
                s.add(lst)
                await s.flush()
                task = TaskRow(
                    list_id=lst.id, title="Rake", created_by=user.id,
                    tenant_id=first, persona_id="default",
                )  # fmt: skip
                s.add(task)
                await s.flush()
                for row_id in (user.id, lst.id, task.id):
                    assert uuid.UUID(row_id).version == 7

            with pytest.raises(IntegrityError):  # no such group: refused by the foreign key
                async for s in db.session():
                    s.add(
                        ListRow(
                            name="Nowhere",
                            type="master",
                            owner_user_id=user.id,
                            tenant_id=str(uuid.uuid4()),
                            persona_id="default",
                        )  # fmt: skip
                    )
        finally:
            await db.dispose()

    asyncio.run(go())


@pytest.mark.anyio
async def test_the_app_scopes_requests_to_its_group(app, household):
    # STAX_GROUP's default slug is "stax": the group conftest made with id TENANT.
    assert await app.state.container.group_id() == TENANT
    uid = await household.person("Pat Parent", "admin")
    c = await household.client_for(uid)
    r = await c.post("/api/v1/tasks", json={"title": "Sweep"})
    assert r.status_code in (200, 201), r.text
    await c.aclose()
    engine = create_async_engine(app.state.container.settings.database_url)
    async with engine.connect() as conn:
        tenants = (await conn.execute(text("SELECT DISTINCT tenant_id FROM stax.tasks"))).all()
    await engine.dispose()
    assert tenants == [(TENANT,)]


def test_tables_live_in_the_stax_schema(database_url):
    async def go() -> tuple[list[str], list[str]]:
        engine = create_async_engine(database_url)
        async with engine.connect() as conn:
            stax = await conn.execute(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'stax' ORDER BY table_name"
                )
            )
            public = await conn.execute(
                text(
                    "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
                )
            )
            names = (list(stax.scalars()), list(public.scalars()))
        await engine.dispose()
        return names

    stax, public = asyncio.run(go())
    assert stax == sorted([*(t.name for t in Base.metadata.sorted_tables), "alembic_version"])
    assert public == []


def test_refuses_a_database_with_the_old_tables():
    url = fresh_postgres(os.environ["TEST_POSTGRES_URL"], scratch_db_name("stax_old_layout_test"))

    async def old_layout() -> None:
        engine = create_async_engine(url)
        async with engine.begin() as conn:
            await conn.execute(text("CREATE TABLE public.tasks (id text PRIMARY KEY)"))
        await engine.dispose()

    asyncio.run(old_layout())
    with pytest.raises(RuntimeError, match="import script"):
        migrate(url)


def test_stax_track_alone_asks_for_sanes_first():
    url = fresh_postgres(os.environ["TEST_POSTGRES_URL"], scratch_db_name("stax_no_sane_test"))
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["url"] = url
    cfg.attributes["configure_logger"] = False
    with pytest.raises(RuntimeError, match="sane_core.cli db upgrade"):
        command.upgrade(cfg, "head")
