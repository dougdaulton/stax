"""Declarative base for Stax's own tables, on sane-core's conventions.

Stax's tables live in the ``stax`` Postgres schema, beside Sane's own ``sane``
schema, and are migrated by Stax's own Alembic track (``alembic/``). Ids are
UUIDv7 strings, timestamps are timezone-aware, and a household-owned table
points at ``sane.tenants`` with a real foreign key (``TenantScopedMixin``): the
household is one Sane group. Every read of a household-owned table goes
through :func:`scoped`. See Sane's docs/DATA_MODEL.md.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sane_core.database import JSONDocument, TimestampMixin, UUIDMixin, new_uuid
from sane_core.migrations import schema_metadata
from sane_core.tenancy.filter import scope_to_tenant
from sane_core.tenancy.models import TenantScopedMixin
from sqlalchemy import Select
from sqlalchemy.orm import DeclarativeBase

__all__ = [
    "SCHEMA",
    "Base",
    "JSONDocument",
    "TenantScopedMixin",
    "TimestampMixin",
    "UUIDMixin",
    "new_uuid",
    "scoped",
    "utcnow",
]

# Stax's Postgres schema and the name of its Alembic track.
SCHEMA = "stax"


class Base(DeclarativeBase):
    metadata = schema_metadata(SCHEMA)


def utcnow() -> datetime:
    return datetime.now(UTC)


def scoped(stmt: Select[Any], model: type, scope: Any) -> Select[Any]:
    """The ONE scoped-read function: Sane's ``scope_to_tenant``.

    Every read of a household table goes through here. Rows from another group
    or persona are absent, never a 403. Stax's soft-deleted rows (tasks and
    payments with ``deleted_at``) stay visible here, as they always have: each
    query leaves them out where it should (``deleted_at IS NULL``), so Sane's
    own soft-delete filter isn't added on top.
    """
    return scope_to_tenant(stmt, model, scope, include_deleted=True)
