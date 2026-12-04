# SPDX-License-Identifier: Apache-2.0
"""Declarative base, column mixins and the one scoped-read function.

Copied from Sane (tortu-ai/sane, core/backend/sane_core/database.py and
tenancy/models.py + tenancy/filter.py), Apache-2.0, so this app can follow
Sane's conventions without depending on it. See NOTICE. At migration these are
replaced by imports from sane_core.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import DateTime, Index, MetaData, Select, String
from sqlalchemy.orm import DeclarativeBase, Mapped, declared_attr, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def new_uuid() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(UTC)


class UUIDMixin:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class TenantScopedMixin:
    """``tenant_id`` + ``persona_id`` text slugs with one composite index (Sane's shape)."""

    tenant_id: Mapped[str] = mapped_column(String(100), nullable=False)
    persona_id: Mapped[str] = mapped_column(String(100), nullable=False)

    @declared_attr.directive
    def __table_args__(cls) -> tuple:
        return (
            Index(
                f"ix_{cls.__tablename__}_tenant_id_persona_id",  # type: ignore[attr-defined]
                "tenant_id",
                "persona_id",
            ),
        )


def scoped(stmt: Select[Any], model: type, scope: Any) -> Select[Any]:
    """The ONE scoped-read function (Sane's ``scope_to_tenant``).

    Every read of a tenant-scoped table goes through here. Rows from another
    tenant or persona are absent, never a 403.
    """
    return stmt.where(
        model.tenant_id == scope.tenant_id,  # type: ignore[attr-defined]
        model.persona_id == scope.persona_id,  # type: ignore[attr-defined]
    )
