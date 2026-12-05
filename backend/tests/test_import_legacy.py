"""import-legacy: a Stax database from before Sane into the stax schema.

Two old layouts, both fixtures with the same fictional household:
``legacy_drizzle_*.sql`` (the Next.js app's database, as drizzle-kit made it)
and ``legacy_python.sql`` (the same data after the Python app's old track,
0001 and 0002, converted it).
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app import cli
from app.adapters.sql.legacy_import import (
    LegacyImportError,
    carried_tables,
    mask_emails,
    run_import,
)

from .conftest import PERSONA, TENANT, fresh_postgres, make_settings, migrate, scratch_db_name

pytestmark = pytest.mark.skipif(
    not os.environ.get("TEST_POSTGRES_URL"), reason="set TEST_POSTGRES_URL to run"
)

FIXTURES = Path(__file__).parent / "fixtures"
DRIZZLE = ("legacy_drizzle_schema.sql", "legacy_drizzle_data.sql")
PYTHON = ("legacy_python.sql",)
ROWS = 32  # rows the fixtures carry, across 29 tables


def _run_sql(url: str, *sql: str) -> None:
    import asyncpg

    async def go() -> None:
        u = make_url(url)
        conn = await asyncpg.connect(
            user=u.username, password=u.password, host=u.host, port=u.port, database=u.database
        )
        try:
            for chunk in sql:
                await conn.execute(chunk)  # simple-query protocol: whole files, as psql runs them
        finally:
            await conn.close()

    asyncio.run(go())


def _old_database(name: str, files: tuple[str, ...], *extra: str) -> str:
    url = fresh_postgres(os.environ["TEST_POSTGRES_URL"], scratch_db_name(name))
    _run_sql(url, *((FIXTURES / f).read_text() for f in files), *extra)
    return url


def _query(url: str, sql: str) -> list:
    async def go() -> list:
        engine = create_async_engine(url)
        async with engine.connect() as conn:
            rows = (await conn.execute(text(sql))).fetchall()
        await engine.dispose()
        return rows

    return asyncio.run(go())


def _import(source: str, target: str, *, apply: bool, **settings):
    return asyncio.run(
        run_import(source, target, apply=apply, settings=make_settings(target, **settings))
    )


def _stax_rows(url: str) -> int:
    union = " UNION ALL ".join(f"SELECT count(*) AS n FROM stax.{t.name}" for t in carried_tables())
    return _query(url, f"SELECT sum(n) FROM ({union}) AS c")[0][0]


@pytest.fixture
def drizzle_url() -> str:
    return _old_database("stax_legacy_drizzle", DRIZZLE)


@pytest.fixture
def python_url() -> str:
    return _old_database("stax_legacy_python", PYTHON)


def test_dry_run_writes_nothing(drizzle_url, database_url):
    outcome = _import(drizzle_url, database_url, apply=False)
    assert outcome.status == "dry_run" and outcome.exit_code == 0
    assert sum(r.new for r in outcome.results.values()) == ROWS
    assert _stax_rows(database_url) == 0
    assert "Dry run, rolled back" in outcome.lines[-1]


def test_imports_the_nextjs_layout(drizzle_url, database_url):
    outcome = _import(drizzle_url, database_url, apply=True)
    assert outcome.status == "imported", outcome.lines
    assert outcome.problems == []
    assert len(outcome.results) == len(carried_tables())
    assert _stax_rows(database_url) == ROWS

    users = {r.id: r for r in _query(database_url, "SELECT * FROM stax.users")}
    assert users["u-admin"].role == "admin" and users["u-new"].role == "captain"
    # An Auth.js account meant "signed in before"; no account, still pending.
    assert users["u-kid"].email_verified is not None
    assert users["u-new"].email_verified is None
    assert users["u-admin"].created_at.tzinfo is not None
    assert users["u-admin"].created_at.hour == 8  # naive values were UTC

    (k1,) = _query(database_url, "SELECT * FROM stax.tasks WHERE id = 'k-1'")
    assert (k1.kind, k1.priority, k1.status) == ("chore", "p1", "done")
    assert k1.days_of_week == [1, 3] and k1.photo_urls == ["/a.jpg"]
    assert (k1.tenant_id, k1.persona_id) == (TENANT, PERSONA)
    scopes = _query(
        database_url,
        "SELECT DISTINCT tenant_id, persona_id FROM stax.teams UNION "
        "SELECT DISTINCT tenant_id, persona_id FROM stax.day_sheets",
    )
    assert scopes == [(TENANT, PERSONA)]
    (sheet,) = _query(database_url, "SELECT task_ids FROM stax.day_sheets")
    assert sheet.task_ids == ["k-1"]  # ids are kept, so links inside JSON still hold
    # Sign-in state isn't carried: Sane holds it now, and people link their
    # Sane account the first time they sign in.
    linked = "SELECT count(*) FROM stax.users WHERE account_id IS NOT NULL"
    assert _query(database_url, linked)[0][0] == 0


def test_running_it_again_adds_nothing(drizzle_url, database_url):
    _import(drizzle_url, database_url, apply=True)
    again = _import(drizzle_url, database_url, apply=True)
    assert again.status == "imported" and again.problems == []
    assert sum(r.new for r in again.results.values()) == 0
    assert sum(r.already for r in again.results.values()) == ROWS
    assert again.lines[-1] == "Nothing new: every row is already here."
    assert _stax_rows(database_url) == ROWS


def test_imports_the_python_layout(python_url, database_url):
    outcome = _import(python_url, database_url, apply=True)
    assert outcome.status == "imported", outcome.lines
    assert _stax_rows(database_url) == ROWS
    assert any("1 auth_sessions, 1 magic_link_tokens" in line for line in outcome.lines)
    (row,) = _query(database_url, "SELECT DISTINCT tenant_id FROM stax.tasks")
    assert row.tenant_id == TENANT  # the old text "local" is now the Sane group


def test_both_layouts_carry_the_same_rows(drizzle_url, python_url, database_url):
    _import(drizzle_url, database_url, apply=True)
    from_python = _import(python_url, database_url, apply=True)
    assert sum(r.already for r in from_python.results.values()) == ROWS


def test_a_failing_row_rolls_everything_back_and_masks_emails(drizzle_url, database_url):
    # Someone else here already has Dana's email: her row can't go in, nor can
    # the rows that point at her.
    _run_sql(
        database_url,
        "INSERT INTO stax.users "
        "(id, name, email, role, notify_pref, google_tasks_enabled, created_at) "
        "VALUES ('someone', 'Other', 'dana@example.com', 'member', 'email', false, now())",
    )
    outcome = _import(drizzle_url, database_url, apply=True)
    assert outcome.status == "blocked" and outcome.exit_code == 1
    assert any(p.startswith("users u-admin:") for p in outcome.problems)
    assert any(p.startswith("lists l-master:") for p in outcome.problems)
    report = "\n".join(outcome.lines)
    assert "@" not in report
    assert report.endswith("Rolled back: nothing was written.")
    assert _stax_rows(database_url) == 1  # only the row that was already there


def test_refuses_two_households(python_url, database_url):
    _run_sql(python_url, "UPDATE public.tags SET tenant_id = 'elsewhere'")
    outcome = _import(python_url, database_url, apply=True)
    assert outcome.status == "blocked"
    assert "2 households" in outcome.problems[0]
    assert _stax_rows(database_url) == 0


def test_refuses_an_upgraded_source(database_url):
    with pytest.raises(LegacyImportError, match="has Sane's tables"):
        _import(database_url, database_url, apply=False)


def test_refuses_a_target_that_isnt_upgraded(drizzle_url):
    bare = fresh_postgres(os.environ["TEST_POSTGRES_URL"], scratch_db_name("stax_bare_target"))
    with pytest.raises(LegacyImportError, match="db upgrade"):
        _import(drizzle_url, bare, apply=False)


def test_refuses_in_demo_mode(drizzle_url, database_url):
    with pytest.raises(LegacyImportError, match="DEMO"):
        _import(drizzle_url, database_url, apply=False, demo=True)


def test_db_upgrade_points_an_old_database_at_the_import(drizzle_url, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", drizzle_url)
    assert cli.main(["db", "upgrade"]) == 1
    assert "import-legacy" in capsys.readouterr().err


def test_cli_dry_run(drizzle_url, database_url, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", database_url)
    assert cli.main(["import-legacy", "--from-url", drizzle_url]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Stax legacy import: DRY RUN")
    assert ":stax@" not in out  # the password is hidden
    assert _stax_rows(database_url) == 0


def test_migrated_database_still_upgrades(database_url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", database_url)
    migrate(database_url)  # an upgraded database isn't mistaken for an old one
    assert not cli._has_old_layout(database_url)


def test_mask_emails():
    assert mask_emails("Key (email)=(dana@example.com) already exists.") == (
        "Key (email)=(x) already exists."
    )


def test_db_upgrade_takes_the_plain_url_the_compose_files_give(monkeypatch):
    # deploy/compose.yml gives postgresql://; Sane's commands need it as asyncpg.
    url = fresh_postgres(os.environ["TEST_POSTGRES_URL"], scratch_db_name("stax_plain_url"))
    monkeypatch.setenv("DATABASE_URL", url.replace("postgresql+asyncpg://", "postgresql://"))
    assert cli.main(["db", "upgrade"]) == 0
    assert _query(url, "SELECT to_regclass('stax.tasks') IS NOT NULL")[0][0]
