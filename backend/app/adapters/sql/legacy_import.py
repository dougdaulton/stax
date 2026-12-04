"""One-time import of a Stax database from before Sane: ``python -m app.cli import-legacy``.

Stax before Sane kept its tables in Postgres's ``public`` schema, in one of two
layouts:

* the Next.js app's (Drizzle): Postgres enum types, ``timestamp without time
  zone`` holding UTC, no ``tenant_id``, and Auth.js's ``accounts``,
  ``sessions`` and ``verification_tokens``;
* the Python app's (its old Alembic track, 0001 and 0002): the same tables and
  columns with ``varchar`` enums, ``timestamptz``, text ``tenant_id`` and
  ``persona_id``, and its own ``auth_sessions`` and ``magic_link_tokens``.

Stax on Sane has the same tables and columns in the ``stax`` schema, so the
import copies them table by table: every column the old table and the new one
share, with naive timestamps read as UTC, and every household row moved into
Stax's group (a row in ``sane.tenants``, ``STAX_GROUP``) and persona
(``STAX_PERSONA_ID``). People stay in Stax's own ``users`` table, as sign-in
is still Stax's own. Ids are kept as they are, so every link between rows (the
task ids inside day sheets, payments and claims, series ids, media URLs) still
holds; rows made after the move get UUIDv7 ids. On a Next.js database a person
with an Auth.js account counts as signed in before (``email_verified``), as the
Python app's own conversion did.

Not carried: sessions and sign-in links (``auth_sessions``,
``magic_link_tokens`` and Auth.js's tables), so everyone signs in again.
Uploaded files live outside the database (``UPLOADS_DIR``): copy that folder
across by hand.

The old database is a separate database (a restored copy of the old one), read
in a read-only transaction: nothing in it is changed. It has to be separate:
Stax's new track refuses a database that still holds the old tables.

Every row is written with ``ON CONFLICT DO NOTHING``, so running it again adds
only what isn't there yet: a second run reports every row as already there.
Each row goes in under its own savepoint, so one bad row is reported and the
rest are still checked. Everything is one transaction: a dry run (the default)
always rolls back, and ``--apply`` commits only if no row failed.

The report holds counts, ids and constraint names only. Email addresses in a
database error are masked as ``x``, so the output can be shared.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sane_core.tenancy.models import Tenant
from sqlalchemy import MetaData, Table, pool, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection, make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from ...config import Settings
from . import tables as _tables  # noqa: F401  (fills Base.metadata)
from .base import SCHEMA, Base, new_uuid

# Held for the import's transaction, so two runs at once can't both write.
LOCK_KEY = 0x7374617869  # "staxi"

# Stax's tables that the import leaves empty: sign-in state, made fresh on Sane.
NOT_CARRIED = ("auth_sessions", "magic_link_tokens")
# Old sign-in tables that aren't carried (the Python app's, then Auth.js's).
OLD_SIGN_IN = ("auth_sessions", "magic_link_tokens", "accounts", "sessions", "verification_tokens")
# The old Python track's revisions, as recorded in public.alembic_version.
PYTHON_REVISIONS = frozenset({"0001", "0002"})
SCOPE_COLUMNS = ("tenant_id", "persona_id")

EMAIL = re.compile(r"[^\s@'\"()<>,=]+@[^\s@'\"()<>,=]+")


class LegacyImportError(RuntimeError):
    """The source or target database isn't what the import expects."""


def mask_emails(message: str) -> str:
    """``message`` with every email address replaced by ``x``."""
    return EMAIL.sub("x", message)


def async_url(url: str) -> str:
    """``url`` with the asyncpg driver (accepts the plain ``postgres://`` form)."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+asyncpg://" + url[len(prefix) :]
    return url


def describe_url(url: str) -> str:
    """``url`` without its password, for messages."""
    return make_url(async_url(url)).render_as_string(hide_password=True)


def _utc(value: Any) -> Any:
    # The Next.js app's columns were timestamp without time zone, holding UTC.
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def carried_tables() -> list[Table]:
    """Stax's tables the import fills, parents before children."""
    return [t for t in Base.metadata.sorted_tables if t.name not in NOT_CARRIED]


# -- the old database ------------------------------------------------------------


@dataclass
class OldTable:
    name: str
    columns: list[str]  # the columns it shares with Stax's table
    rows: list[dict[str, Any]]


@dataclass
class Legacy:
    """What the old database holds."""

    database: str
    layout: str  # "Next.js" or "Python"
    alembic_version: str | None
    tables: dict[str, OldTable]
    scopes: set[tuple[str, str]]  # distinct (tenant_id, persona_id) on the Python layout
    not_carried: dict[str, int]
    other_tables: list[str]  # in public, not Stax's: left alone


def _reflect(sync: Connection, names: Sequence[str]) -> MetaData:
    md = MetaData()
    md.reflect(sync, schema="public", only=list(names))
    return md


async def read_legacy(source_url: str) -> Legacy:
    """Read the old tables from ``source_url``, in a read-only transaction."""
    engine = create_async_engine(async_url(source_url), poolclass=pool.NullPool)
    try:
        async with engine.connect() as c:
            await c.execute(text("SET TRANSACTION READ ONLY"))
            return await _read(c)
    finally:
        await engine.dispose()


async def _read(c: AsyncConnection) -> Legacy:
    if await c.scalar(text("SELECT to_regclass('sane.tenants')")) is not None:
        raise LegacyImportError(
            "The --from-url database has Sane's tables: point it at the old database "
            "(a restored copy of it), not the upgraded one."
        )
    present = set(
        (
            await c.execute(
                text(
                    "SELECT c.relname FROM pg_class c "
                    "JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')"
                )
            )
        ).scalars()
    )
    missing = [t for t in ("users", "tasks") if t not in present]
    if missing:
        raise LegacyImportError(
            "The --from-url database has no "
            + " or ".join(f"public.{t}" for t in missing)
            + ": is it Stax's old database?"
        )
    version = None
    if "alembic_version" in present:
        version = await c.scalar(text("SELECT version_num FROM public.alembic_version"))
    layout = "Python" if version in PYTHON_REVISIONS else "Next.js"

    wanted = [t for t in carried_tables() if t.name in present]
    names = [t.name for t in wanted]
    if "accounts" in present:
        names.append("accounts")
    md = await c.run_sync(_reflect, names)
    tables: dict[str, OldTable] = {}
    scopes: set[tuple[str, str]] = set()
    for target in wanted:
        old = md.tables[f"public.{target.name}"]
        shared = [col.name for col in target.columns if col.name in old.c]
        rows = [
            {k: _utc(v) for k, v in r._mapping.items()}
            for r in await c.execute(select(*(old.c[n] for n in shared)))
        ]
        if all(s in old.c for s in SCOPE_COLUMNS):
            scopes |= {(r["tenant_id"], r["persona_id"]) for r in rows}
        tables[target.name] = OldTable(target.name, shared, rows)

    # Signed in at least once used to mean "has an Auth.js account".
    if "public.accounts" in md.tables and "users" in tables:
        signed_in = set((await c.execute(select(md.tables["public.accounts"].c.user_id))).scalars())
        for row in tables["users"].rows:
            if row.get("email_verified") is None and row["id"] in signed_in:
                row["email_verified"] = row.get("created_at")

    not_carried = {}
    for t in OLD_SIGN_IN:
        if t in present:
            not_carried[t] = await c.scalar(text(f'SELECT count(*) FROM public."{t}"'))
    known = {t.name for t in Base.metadata.sorted_tables} | set(OLD_SIGN_IN) | {"alembic_version"}
    other = sorted(t for t in present if t not in known)
    database = await c.scalar(text("SELECT current_database()"))
    return Legacy(database, layout, version, tables, scopes, not_carried, other)


# -- writing ---------------------------------------------------------------------


@dataclass
class TableResult:
    old: int = 0
    new: int = 0
    already: int = 0
    failed: int = 0


@dataclass
class Outcome:
    status: str  # "dry_run", "imported" or "blocked"
    results: dict[str, TableResult] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)

    @property
    def exit_code(self) -> int:
        return 1 if self.status == "blocked" else 0


def _key(table: Table, row: dict[str, Any]) -> str:
    return "/".join(str(row.get(col.name)) for col in table.primary_key.columns)


def _reason(exc: DBAPIError) -> str:
    """A short, shareable reason: the constraint or column, and Postgres's detail."""
    cause = getattr(exc.orig, "__cause__", None)
    parts = []
    for attr in ("constraint_name", "column_name"):
        value = getattr(cause, attr, None)
        if value:
            parts.append(f"{attr.split('_')[0]} {value}")
    detail = getattr(cause, "detail", None) or getattr(cause, "message", None)
    if detail:
        parts.append(str(detail))
    if not parts:
        parts.append(str(exc.orig).splitlines()[0])
    kind = type(cause or exc.orig).__name__
    return mask_emails(f"{kind}: " + "; ".join(parts))


async def _group(c: AsyncConnection, settings: Settings) -> tuple[str, bool]:
    """Stax's group id, made here (inside the import's transaction) if it isn't there."""
    found = await c.scalar(select(Tenant.id).where(Tenant.slug == settings.stax_group))
    if found is not None:
        return found, True
    group_id = new_uuid()
    await c.execute(
        insert(Tenant.__table__).values(
            id=group_id,
            slug=settings.stax_group,
            display_name=settings.stax_group_name,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
    )
    return group_id, False


async def _check_target(c: AsyncConnection) -> None:
    for table in ("sane.tenants", f"{SCHEMA}.tasks"):
        if await c.scalar(text(f"SELECT to_regclass('{table}')")) is None:
            raise LegacyImportError(
                f"The target database has no {table}: "
                "run `python -m app.cli db upgrade` on it first."
            )


async def _write_table(
    c: AsyncConnection, table: Table, old: OldTable, scope: dict[str, str]
) -> tuple[TableResult, list[str]]:
    result = TableResult(old=len(old.rows))
    problems: list[str] = []
    pk = list(table.primary_key.columns)
    scoped = all(s in table.c for s in SCOPE_COLUMNS)
    for row in old.rows:
        values = dict(row)
        if scoped:
            values.update(scope)
        stmt = insert(table).values(**values).on_conflict_do_nothing().returning(pk[0])
        try:
            async with c.begin_nested():
                written = (await c.execute(stmt)).first()
        except DBAPIError as exc:
            result.failed += 1
            problems.append(f"{table.name} {_key(table, row)}: {_reason(exc)}")
            continue
        if written is not None:
            result.new += 1
            continue
        here = await c.scalar(
            select(pk[0]).where(*(col == row.get(col.name) for col in pk)).limit(1)
        )
        if here is not None:
            result.already += 1
        else:  # skipped for another unique column (an email, a tag name, a token)
            result.failed += 1
            problems.append(
                f"{table.name} {_key(table, row)}: another row here already has one of "
                "its unique values"
            )
    return result, problems


def _report(legacy: Legacy, outcome: Outcome, settings: Settings, group_exists: bool) -> list[str]:
    where = f"the old track at {legacy.alembic_version}" if legacy.alembic_version else "Drizzle"
    lines = [
        f'From: database "{legacy.database}" ({legacy.layout} layout, {where})',
        f'Into: Stax\'s group "{settings.stax_group}"'
        + (" (exists)" if group_exists else " (made by this import)")
        + f', persona "{settings.stax_persona_id}"',
        "",
        f"{'table':<20}{'old':>7}{'new':>7}{'already':>9}{'failed':>8}",
    ]
    for name, r in outcome.results.items():
        lines.append(f"{name:<20}{r.old:>7}{r.new:>7}{r.already:>9}{r.failed:>8}")
    total = TableResult(
        old=sum(r.old for r in outcome.results.values()),
        new=sum(r.new for r in outcome.results.values()),
        already=sum(r.already for r in outcome.results.values()),
        failed=sum(r.failed for r in outcome.results.values()),
    )
    lines.append(f"{'all':<20}{total.old:>7}{total.new:>7}{total.already:>9}{total.failed:>8}")
    absent = [t.name for t in carried_tables() if t.name not in legacy.tables]
    if absent:
        lines.append("Not in the old database (left empty): " + ", ".join(absent))
    if legacy.not_carried:
        lines.append(
            "Not carried (everyone signs in again): "
            + ", ".join(f"{n} {t}" for t, n in legacy.not_carried.items())
        )
    if legacy.other_tables:
        lines.append("Other old tables, not Stax's, left alone: " + ", ".join(legacy.other_tables))
    lines.append(
        "Uploaded files aren't in the database: copy the old UPLOADS_DIR to the new one by hand."
    )
    if outcome.problems:
        lines += ["", "Problems (fix these in the old database's copy, then run again):"]
        lines += [f"  - {p}" for p in outcome.problems]
    return lines


async def run_import(
    source_url: str, target_url: str, *, apply: bool, settings: Settings
) -> Outcome:
    """Import (``apply``) or show what an import would do (a dry run, rolled back)."""
    if settings.demo:
        raise LegacyImportError("DEMO is set: the import is for a real Stax database only.")
    legacy = await read_legacy(source_url)
    outcome = Outcome(status="dry_run")
    if len(legacy.scopes) > 1:
        outcome.status = "blocked"
        outcome.problems.append(
            f"the old database holds {len(legacy.scopes)} households (tenant/persona pairs); "
            "the import carries one"
        )
        outcome.lines = [*_report(legacy, outcome, settings, False), "", "Nothing was written."]
        return outcome

    engine = create_async_engine(async_url(target_url), poolclass=pool.NullPool)
    try:
        async with engine.connect() as c:
            tx = await c.begin()
            try:
                await _check_target(c)
                await c.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": LOCK_KEY})
                group_id, group_exists = await _group(c, settings)
                scope = {"tenant_id": group_id, "persona_id": settings.stax_persona_id}
                for table in carried_tables():
                    old = legacy.tables.get(table.name)
                    if old is None:
                        continue
                    result, problems = await _write_table(c, table, old, scope)
                    outcome.results[table.name] = result
                    outcome.problems += problems
                if outcome.problems:
                    outcome.status = "blocked"
                elif apply:
                    outcome.status = "imported"
            finally:
                if outcome.status == "imported":
                    await tx.commit()
                else:
                    await tx.rollback()
    finally:
        await engine.dispose()

    lines = _report(legacy, outcome, settings, group_exists)
    if outcome.status == "blocked":
        lines += ["", "Rolled back: nothing was written."]
    elif outcome.status == "dry_run":
        lines += ["", "Dry run, rolled back: nothing was written. Run again with --apply."]
    elif not any(r.new for r in outcome.results.values()):
        lines += ["", "Nothing new: every row is already here."]
    else:
        lines += [
            "",
            "Imported, in one transaction. Running it again adds nothing that's already here.",
            "The old database is untouched; drop that copy once you're happy with the new site.",
        ]
    outcome.lines = lines
    return outcome
