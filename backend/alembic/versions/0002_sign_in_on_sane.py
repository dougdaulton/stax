"""Sign-in on Sane: people point at Sane accounts; Stax's own sessions go.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-05

Sign-in is Sane's now (``sane.users``, ``sane.sessions``, Sane's emailed
links). A person in ``stax.users`` who signs in gets ``account_id``, a real
foreign key to their Sane account; crew added by name only keep it empty.
Stax's own ``auth_sessions`` and ``magic_link_tokens`` are dropped: everyone
signs in again once, through Sane.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("account_id", sa.String(length=36), nullable=True), schema="stax"
    )
    op.create_foreign_key(
        op.f("fk_users_account_id_users"),
        "users",
        "users",
        ["account_id"],
        ["id"],
        source_schema="stax",
        referent_schema="sane",
        ondelete="SET NULL",
    )
    op.create_unique_constraint(op.f("uq_users_account_id"), "users", ["account_id"], schema="stax")
    op.drop_index(op.f("ix_auth_sessions_user_id"), table_name="auth_sessions", schema="stax")
    op.drop_table("auth_sessions", schema="stax")
    op.drop_index(op.f("ix_magic_link_tokens_email"), table_name="magic_link_tokens", schema="stax")
    op.drop_table("magic_link_tokens", schema="stax")


def downgrade() -> None:
    op.create_table(
        "magic_link_tokens",
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_magic_link_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_magic_link_tokens_token_hash")),
        schema="stax",
    )
    op.create_index(
        op.f("ix_magic_link_tokens_email"),
        "magic_link_tokens",
        ["email"],
        unique=False,
        schema="stax",
    )
    op.create_table(
        "auth_sessions",
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_agent", sa.String(length=500), nullable=True),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["stax.users.id"],
            name=op.f("fk_auth_sessions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_auth_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_auth_sessions_token_hash")),
        schema="stax",
    )
    op.create_index(
        op.f("ix_auth_sessions_user_id"), "auth_sessions", ["user_id"], unique=False, schema="stax"
    )
    op.drop_constraint(op.f("uq_users_account_id"), "users", schema="stax", type_="unique")
    op.drop_constraint(
        op.f("fk_users_account_id_users"), "users", schema="stax", type_="foreignkey"
    )
    op.drop_column("users", "account_id", schema="stax")
