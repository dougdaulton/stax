"""Stax's tables in the stax schema.

Revision ID: 0001
Revises:
Create Date: 2026-12-03

The baseline of Stax's own track. Sane's track runs first (``python -m
sane_core.cli db upgrade``), so ``sane.tenants``, which every household row
points at, already exists. Ids are UUIDv7 strings from the app.

A database from before Stax ran on Sane keeps its tables in ``public`` (the
old track's 0001 and 0002). This migration refuses to run on one, so a
redeploy can't come up with empty tables beside the old ones: upgrade a new
database and bring the old rows across with the import script
(``python -m app.cli import-legacy``) instead.
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# Tables only the old layout has in ``public``; any one of them means old data.
OLD_TABLES = ("tasks", "lists", "teams")

OLD_TABLES_MESSAGE = (
    "This database still holds Stax's tables from before Sane (public.tasks and the rest). "
    "Upgrade a new, empty database instead and bring the rows across with the import "
    "script: python -m app.cli import-legacy (docs/Import_Legacy.md)."
)


NO_SANE_MESSAGE = (
    "Sane's tables aren't in this database yet (sane.tenants). Run "
    "`python -m sane_core.cli db upgrade` from backend/: it brings Sane's track "
    "to head, then Stax's."
)


def _check_database() -> None:
    if op.get_context().as_sql:  # offline (--sql): nothing to look at
        return
    bind = op.get_bind()
    for table in OLD_TABLES:
        if bind.scalar(sa.text(f"SELECT to_regclass('public.{table}')")) is not None:
            raise RuntimeError(OLD_TABLES_MESSAGE)
    if bind.scalar(sa.text("SELECT to_regclass('sane.tenants')")) is None:
        raise RuntimeError(NO_SANE_MESSAGE)


def upgrade() -> None:
    _check_database()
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
        "settings",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_settings")),
        schema="stax",
    )
    op.create_table(
        "tags",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("color", sa.Text(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["sane.tenants.id"],
            name=op.f("fk_tags_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tags")),
        sa.UniqueConstraint("tenant_id", "persona_id", "name", name="uq_tags_scope_name"),
        schema="stax",
    )
    op.create_index(
        "ix_tags_tenant_id_persona_id",
        "tags",
        ["tenant_id", "persona_id"],
        unique=False,
        schema="stax",
    )
    op.create_table(
        "teams",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("is_family", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["sane.tenants.id"],
            name=op.f("fk_teams_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_teams")),
        schema="stax",
    )
    op.create_index(
        "ix_teams_tenant_id_persona_id",
        "teams",
        ["tenant_id", "persona_id"],
        unique=False,
        schema="stax",
    )
    op.create_table(
        "users",
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column("email", sa.Text(), nullable=True),
        sa.Column("email_verified", sa.DateTime(timezone=True), nullable=True),
        sa.Column("image", sa.Text(), nullable=True),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("phone", sa.Text(), nullable=True),
        sa.Column("payment_method", sa.String(length=20), nullable=True),
        sa.Column("payment_handle", sa.Text(), nullable=True),
        sa.Column("notify_pref", sa.String(length=20), nullable=False),
        sa.Column("google_tasks_enabled", sa.Boolean(), nullable=False),
        sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.CheckConstraint(
            "notify_pref IN ('sms', 'email', 'both')", name=op.f("ck_users_notify_pref")
        ),
        sa.CheckConstraint(
            "payment_method IN ('venmo', 'paypal', 'cashapp', 'zelle', 'cash')",
            name=op.f("ck_users_payment_method"),
        ),
        sa.CheckConstraint("role IN ('admin', 'captain', 'member')", name=op.f("ck_users_role")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
        schema="stax",
    )
    op.create_table(
        "ai_conversations",
        sa.Column("owner_user_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["stax.users.id"],
            name=op.f("fk_ai_conversations_owner_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["sane.tenants.id"],
            name=op.f("fk_ai_conversations_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_conversations")),
        schema="stax",
    )
    op.create_index(
        "ix_ai_conversations_tenant_id_persona_id",
        "ai_conversations",
        ["tenant_id", "persona_id"],
        unique=False,
        schema="stax",
    )
    op.create_table(
        "audit_log",
        sa.Column("actor_id", sa.String(length=36), nullable=True),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("entity", sa.Text(), nullable=False),
        sa.Column("entity_id", sa.Text(), nullable=True),
        sa.Column(
            "meta",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_id"], ["stax.users.id"], name=op.f("fk_audit_log_actor_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["sane.tenants.id"],
            name=op.f("fk_audit_log_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_log")),
        schema="stax",
    )
    op.create_index(
        "ix_audit_log_tenant_id_persona_id",
        "audit_log",
        ["tenant_id", "persona_id"],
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
    op.create_table(
        "day_sheets",
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column(
            "task_ids",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("total_cents", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("sent_via", sa.String(length=20), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.CheckConstraint("sent_via IN ('sms', 'email')", name=op.f("ck_day_sheets_sent_via")),
        sa.CheckConstraint("status IN ('open', 'sent', 'paid')", name=op.f("ck_day_sheets_status")),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["sane.tenants.id"],
            name=op.f("fk_day_sheets_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["stax.users.id"],
            name=op.f("fk_day_sheets_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_day_sheets")),
        schema="stax",
    )
    op.create_index(
        "day_sheets_user_date_idx", "day_sheets", ["user_id", "date"], unique=True, schema="stax"
    )
    op.create_index(
        "ix_day_sheets_tenant_id_persona_id",
        "day_sheets",
        ["tenant_id", "persona_id"],
        unique=False,
        schema="stax",
    )
    op.create_table(
        "google_sync",
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("google_tasklist_id", sa.Text(), nullable=True),
        sa.Column("google_calendar_connected", sa.Boolean(), nullable=False),
        sa.Column("refresh_token_encrypted", sa.Text(), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["stax.users.id"],
            name=op.f("fk_google_sync_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_google_sync")),
        schema="stax",
    )
    op.create_table(
        "invites",
        sa.Column("email", sa.Text(), nullable=True),
        sa.Column("phone", sa.Text(), nullable=True),
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column("token", sa.Text(), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("payment_method", sa.String(length=20), nullable=True),
        sa.Column("payment_handle", sa.Text(), nullable=True),
        sa.Column("invited_by", sa.String(length=36), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.CheckConstraint(
            "payment_method IN ('venmo', 'paypal', 'cashapp', 'zelle', 'cash')",
            name=op.f("ck_invites_payment_method"),
        ),
        sa.CheckConstraint("role IN ('admin', 'captain', 'member')", name=op.f("ck_invites_role")),
        sa.ForeignKeyConstraint(
            ["accepted_by_user_id"],
            ["stax.users.id"],
            name=op.f("fk_invites_accepted_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["invited_by"], ["stax.users.id"], name=op.f("fk_invites_invited_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["sane.tenants.id"],
            name=op.f("fk_invites_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invites")),
        sa.UniqueConstraint("token", name=op.f("uq_invites_token")),
        schema="stax",
    )
    op.create_index(
        "ix_invites_tenant_id_persona_id",
        "invites",
        ["tenant_id", "persona_id"],
        unique=False,
        schema="stax",
    )
    op.create_table(
        "lists",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("type", sa.String(length=20), nullable=False),
        sa.Column("owner_user_id", sa.String(length=36), nullable=True),
        sa.Column("team_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.CheckConstraint("type IN ('master', 'personal', 'team')", name=op.f("ck_lists_type")),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["stax.users.id"],
            name=op.f("fk_lists_owner_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["team_id"], ["stax.teams.id"], name=op.f("fk_lists_team_id_teams"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["sane.tenants.id"],
            name=op.f("fk_lists_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lists")),
        schema="stax",
    )
    op.create_index(
        "ix_lists_tenant_id_persona_id",
        "lists",
        ["tenant_id", "persona_id"],
        unique=False,
        schema="stax",
    )
    op.create_table(
        "payments",
        sa.Column("payer_id", sa.String(length=36), nullable=False),
        sa.Column("payee_id", sa.String(length=36), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("method", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("external_note", sa.Text(), nullable=True),
        sa.Column(
            "covers_task_ids",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.CheckConstraint(
            "method IN ('venmo', 'paypal', 'cashapp', 'zelle', 'cash')",
            name=op.f("ck_payments_method"),
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'sent', 'confirmed')", name=op.f("ck_payments_status")
        ),
        sa.ForeignKeyConstraint(
            ["payee_id"], ["stax.users.id"], name=op.f("fk_payments_payee_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["payer_id"], ["stax.users.id"], name=op.f("fk_payments_payer_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["sane.tenants.id"],
            name=op.f("fk_payments_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payments")),
        schema="stax",
    )
    op.create_index(
        "ix_payments_tenant_id_persona_id",
        "payments",
        ["tenant_id", "persona_id"],
        unique=False,
        schema="stax",
    )
    op.create_table(
        "pool_claims",
        sa.Column("claimer_user_id", sa.String(length=36), nullable=False),
        sa.Column(
            "task_ids",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("response_message", sa.Text(), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'declined', 'cancelled')",
            name=op.f("ck_pool_claims_status"),
        ),
        sa.ForeignKeyConstraint(
            ["claimer_user_id"],
            ["stax.users.id"],
            name=op.f("fk_pool_claims_claimer_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["sane.tenants.id"],
            name=op.f("fk_pool_claims_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pool_claims")),
        schema="stax",
    )
    op.create_index(
        "ix_pool_claims_tenant_id_persona_id",
        "pool_claims",
        ["tenant_id", "persona_id"],
        unique=False,
        schema="stax",
    )
    op.create_table(
        "projects",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("type", sa.String(length=20), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("owner_user_id", sa.String(length=36), nullable=False),
        sa.Column("date", sa.Date(), nullable=True),
        sa.Column("start_time", sa.Time(), nullable=True),
        sa.Column("end_time", sa.Time(), nullable=True),
        sa.Column("gcal_event_id", sa.Text(), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.CheckConstraint(
            "status IN ('active', 'done', 'archived')", name=op.f("ck_projects_status")
        ),
        sa.CheckConstraint("type IN ('project', 'workday')", name=op.f("ck_projects_type")),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["stax.users.id"],
            name=op.f("fk_projects_owner_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["sane.tenants.id"],
            name=op.f("fk_projects_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_projects")),
        schema="stax",
    )
    op.create_index(
        "ix_projects_tenant_id_persona_id",
        "projects",
        ["tenant_id", "persona_id"],
        unique=False,
        schema="stax",
    )
    op.create_table(
        "push_subs",
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("endpoint", sa.Text(), nullable=False),
        sa.Column("keys_p256dh", sa.Text(), nullable=False),
        sa.Column("keys_auth", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["stax.users.id"],
            name=op.f("fk_push_subs_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_push_subs")),
        sa.UniqueConstraint("endpoint", name=op.f("uq_push_subs_endpoint")),
        schema="stax",
    )
    op.create_table(
        "roadmap_items",
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.CheckConstraint(
            "status IN ('proposed', 'planned', 'building', 'shipped', 'declined')",
            name=op.f("ck_roadmap_items_status"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["stax.users.id"], name=op.f("fk_roadmap_items_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["sane.tenants.id"],
            name=op.f("fk_roadmap_items_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roadmap_items")),
        schema="stax",
    )
    op.create_index(
        "ix_roadmap_items_tenant_id_persona_id",
        "roadmap_items",
        ["tenant_id", "persona_id"],
        unique=False,
        schema="stax",
    )
    op.create_table(
        "team_members",
        sa.Column("team_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["team_id"],
            ["stax.teams.id"],
            name=op.f("fk_team_members_team_id_teams"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["stax.users.id"],
            name=op.f("fk_team_members_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("team_id", "user_id", name=op.f("pk_team_members")),
        schema="stax",
    )
    op.create_table(
        "work_blocks",
        sa.Column("owner_id", sa.String(length=36), nullable=False),
        sa.Column("assignee_user_id", sa.String(length=36), nullable=True),
        sa.Column("assignee_team_id", sa.String(length=36), nullable=True),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=True),
        sa.Column("end_time", sa.Time(), nullable=True),
        sa.Column(
            "task_ids",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("gcal_event_id_owner", sa.Text(), nullable=True),
        sa.Column("gcal_event_id_worker", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.CheckConstraint(
            "status IN ('proposed', 'accepted', 'declined', 'completed')",
            name=op.f("ck_work_blocks_status"),
        ),
        sa.ForeignKeyConstraint(
            ["assignee_team_id"],
            ["stax.teams.id"],
            name=op.f("fk_work_blocks_assignee_team_id_teams"),
        ),
        sa.ForeignKeyConstraint(
            ["assignee_user_id"],
            ["stax.users.id"],
            name=op.f("fk_work_blocks_assignee_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["stax.users.id"], name=op.f("fk_work_blocks_owner_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["sane.tenants.id"],
            name=op.f("fk_work_blocks_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_work_blocks")),
        schema="stax",
    )
    op.create_index(
        "ix_work_blocks_tenant_id_persona_id",
        "work_blocks",
        ["tenant_id", "persona_id"],
        unique=False,
        schema="stax",
    )
    op.create_table(
        "ai_messages",
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "proposal",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column("committed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.CheckConstraint("role IN ('user', 'assistant')", name=op.f("ck_ai_messages_role")),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["stax.ai_conversations.id"],
            name=op.f("fk_ai_messages_conversation_id_ai_conversations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_messages")),
        schema="stax",
    )
    op.create_table(
        "project_invites",
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("counter_date", sa.Date(), nullable=True),
        sa.Column("counter_note", sa.Text(), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('invited', 'accepted', 'declined', 'countered')",
            name=op.f("ck_project_invites_status"),
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["stax.projects.id"],
            name=op.f("fk_project_invites_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["stax.users.id"],
            name=op.f("fk_project_invites_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("project_id", "user_id", name=op.f("pk_project_invites")),
        schema="stax",
    )
    op.create_table(
        "project_members",
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=True),
        sa.Column("team_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["stax.projects.id"],
            name=op.f("fk_project_members_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["team_id"],
            ["stax.teams.id"],
            name=op.f("fk_project_members_team_id_teams"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["stax.users.id"],
            name=op.f("fk_project_members_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_project_members")),
        schema="stax",
    )
    op.create_index(
        "project_members_project_team_uq",
        "project_members",
        ["project_id", "team_id"],
        unique=True,
        schema="stax",
    )
    op.create_index(
        "project_members_project_user_uq",
        "project_members",
        ["project_id", "user_id"],
        unique=True,
        schema="stax",
    )
    op.create_table(
        "roadmap_votes",
        sa.Column("roadmap_item_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("vote", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["roadmap_item_id"],
            ["stax.roadmap_items.id"],
            name=op.f("fk_roadmap_votes_roadmap_item_id_roadmap_items"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["stax.users.id"],
            name=op.f("fk_roadmap_votes_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("roadmap_item_id", "user_id", name=op.f("pk_roadmap_votes")),
        schema="stax",
    )
    op.create_table(
        "tasks",
        sa.Column("list_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("category", sa.Text(), nullable=True),
        sa.Column("color", sa.Text(), nullable=True),
        sa.Column("priority", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("value_cents", sa.Integer(), nullable=True),
        sa.Column("currency", sa.Text(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("recurrence_rule", sa.Text(), nullable=True),
        sa.Column(
            "days_of_week",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column("urgent", sa.Boolean(), nullable=False),
        sa.Column("prioritization_model", sa.String(length=20), nullable=False),
        sa.Column("delay_consequence", sa.Text(), nullable=True),
        sa.Column("quieted_on", sa.Date(), nullable=True),
        sa.Column("project_id", sa.String(length=36), nullable=True),
        sa.Column("source_task_id", sa.String(length=36), nullable=True),
        sa.Column("series_id", sa.String(length=36), nullable=True),
        sa.Column("assigned_to_user_id", sa.String(length=36), nullable=True),
        sa.Column("assigned_team_id", sa.String(length=36), nullable=True),
        sa.Column("photo_required", sa.Boolean(), nullable=False),
        sa.Column(
            "photo_urls",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.String(length=36), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.CheckConstraint(
            "kind IN ('chore', 'opportunity', 'work', 'project', 'pool')",
            name=op.f("ck_tasks_kind"),
        ),
        sa.CheckConstraint(
            "prioritization_model IN ('eisenhower', 'triage')",
            name=op.f("ck_tasks_prioritization_model"),
        ),
        sa.CheckConstraint("priority IN ('p1', 'p2', 'p3')", name=op.f("ck_tasks_priority")),
        sa.CheckConstraint(
            "status IN ('backlog', 'assigned', 'in_progress', 'done', 'verified', 'paid')",
            name=op.f("ck_tasks_status"),
        ),
        sa.ForeignKeyConstraint(
            ["assigned_team_id"], ["stax.teams.id"], name=op.f("fk_tasks_assigned_team_id_teams")
        ),
        sa.ForeignKeyConstraint(
            ["assigned_to_user_id"],
            ["stax.users.id"],
            name=op.f("fk_tasks_assigned_to_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["stax.users.id"], name=op.f("fk_tasks_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["list_id"], ["stax.lists.id"], name=op.f("fk_tasks_list_id_lists"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["stax.projects.id"],
            name=op.f("fk_tasks_project_id_projects"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["sane.tenants.id"],
            name=op.f("fk_tasks_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tasks")),
        schema="stax",
    )
    op.create_index(
        "ix_tasks_tenant_id_persona_id",
        "tasks",
        ["tenant_id", "persona_id"],
        unique=False,
        schema="stax",
    )
    op.create_table(
        "work_day_invites",
        sa.Column("work_block_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("counter_date", sa.Date(), nullable=True),
        sa.Column("counter_note", sa.Text(), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('invited', 'accepted', 'declined', 'countered')",
            name=op.f("ck_work_day_invites_status"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["stax.users.id"],
            name=op.f("fk_work_day_invites_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["work_block_id"],
            ["stax.work_blocks.id"],
            name=op.f("fk_work_day_invites_work_block_id_work_blocks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("work_block_id", "user_id", name=op.f("pk_work_day_invites")),
        schema="stax",
    )
    op.create_table(
        "sync_map",
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("google_task_id", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["stax.tasks.id"],
            name=op.f("fk_sync_map_task_id_tasks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("task_id", "google_task_id", name=op.f("pk_sync_map")),
        schema="stax",
    )
    op.create_table(
        "task_comments",
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("author_id", sa.String(length=36), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "media_ids",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["author_id"], ["stax.users.id"], name=op.f("fk_task_comments_author_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["stax.tasks.id"],
            name=op.f("fk_task_comments_task_id_tasks"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["sane.tenants.id"],
            name=op.f("fk_task_comments_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_task_comments")),
        schema="stax",
    )
    op.create_index(
        "ix_task_comments_tenant_id_persona_id",
        "task_comments",
        ["tenant_id", "persona_id"],
        unique=False,
        schema="stax",
    )
    op.create_table(
        "task_dependencies",
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("depends_on_task_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["depends_on_task_id"],
            ["stax.tasks.id"],
            name=op.f("fk_task_dependencies_depends_on_task_id_tasks"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["stax.tasks.id"],
            name=op.f("fk_task_dependencies_task_id_tasks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("task_id", "depends_on_task_id", name=op.f("pk_task_dependencies")),
        schema="stax",
    )
    op.create_table(
        "task_media",
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("uploader_id", sa.String(length=36), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("thumbnail_url", sa.Text(), nullable=True),
        sa.Column("caption", sa.Text(), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.CheckConstraint("kind IN ('photo', 'video')", name=op.f("ck_task_media_kind")),
        sa.CheckConstraint("role IN ('instruction', 'proof')", name=op.f("ck_task_media_role")),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["stax.tasks.id"],
            name=op.f("fk_task_media_task_id_tasks"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["sane.tenants.id"],
            name=op.f("fk_task_media_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["uploader_id"], ["stax.users.id"], name=op.f("fk_task_media_uploader_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_task_media")),
        schema="stax",
    )
    op.create_index(
        "ix_task_media_tenant_id_persona_id",
        "task_media",
        ["tenant_id", "persona_id"],
        unique=False,
        schema="stax",
    )
    op.create_table(
        "task_occurrences",
        sa.Column("series_id", sa.String(length=36), nullable=False),
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("was_late", sa.Boolean(), nullable=False),
        sa.Column("completed_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["completed_by_user_id"],
            ["stax.users.id"],
            name=op.f("fk_task_occurrences_completed_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["stax.tasks.id"],
            name=op.f("fk_task_occurrences_task_id_tasks"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["sane.tenants.id"],
            name=op.f("fk_task_occurrences_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_task_occurrences")),
        schema="stax",
    )
    op.create_index(
        "ix_task_occurrences_tenant_id_persona_id",
        "task_occurrences",
        ["tenant_id", "persona_id"],
        unique=False,
        schema="stax",
    )
    op.create_table(
        "task_tags",
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("tag_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["tag_id"], ["stax.tags.id"], name=op.f("fk_task_tags_tag_id_tags"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["stax.tasks.id"],
            name=op.f("fk_task_tags_task_id_tasks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("task_id", "tag_id", name=op.f("pk_task_tags")),
        schema="stax",
    )


def downgrade() -> None:
    op.drop_table("task_tags", schema="stax")
    op.drop_index(
        "ix_task_occurrences_tenant_id_persona_id", table_name="task_occurrences", schema="stax"
    )
    op.drop_table("task_occurrences", schema="stax")
    op.drop_index("ix_task_media_tenant_id_persona_id", table_name="task_media", schema="stax")
    op.drop_table("task_media", schema="stax")
    op.drop_table("task_dependencies", schema="stax")
    op.drop_index(
        "ix_task_comments_tenant_id_persona_id", table_name="task_comments", schema="stax"
    )
    op.drop_table("task_comments", schema="stax")
    op.drop_table("sync_map", schema="stax")
    op.drop_table("work_day_invites", schema="stax")
    op.drop_index("ix_tasks_tenant_id_persona_id", table_name="tasks", schema="stax")
    op.drop_table("tasks", schema="stax")
    op.drop_table("roadmap_votes", schema="stax")
    op.drop_index("project_members_project_user_uq", table_name="project_members", schema="stax")
    op.drop_index("project_members_project_team_uq", table_name="project_members", schema="stax")
    op.drop_table("project_members", schema="stax")
    op.drop_table("project_invites", schema="stax")
    op.drop_table("ai_messages", schema="stax")
    op.drop_index("ix_work_blocks_tenant_id_persona_id", table_name="work_blocks", schema="stax")
    op.drop_table("work_blocks", schema="stax")
    op.drop_table("team_members", schema="stax")
    op.drop_index(
        "ix_roadmap_items_tenant_id_persona_id", table_name="roadmap_items", schema="stax"
    )
    op.drop_table("roadmap_items", schema="stax")
    op.drop_table("push_subs", schema="stax")
    op.drop_index("ix_projects_tenant_id_persona_id", table_name="projects", schema="stax")
    op.drop_table("projects", schema="stax")
    op.drop_index("ix_pool_claims_tenant_id_persona_id", table_name="pool_claims", schema="stax")
    op.drop_table("pool_claims", schema="stax")
    op.drop_index("ix_payments_tenant_id_persona_id", table_name="payments", schema="stax")
    op.drop_table("payments", schema="stax")
    op.drop_index("ix_lists_tenant_id_persona_id", table_name="lists", schema="stax")
    op.drop_table("lists", schema="stax")
    op.drop_index("ix_invites_tenant_id_persona_id", table_name="invites", schema="stax")
    op.drop_table("invites", schema="stax")
    op.drop_table("google_sync", schema="stax")
    op.drop_index("ix_day_sheets_tenant_id_persona_id", table_name="day_sheets", schema="stax")
    op.drop_index("day_sheets_user_date_idx", table_name="day_sheets", schema="stax")
    op.drop_table("day_sheets", schema="stax")
    op.drop_index(op.f("ix_auth_sessions_user_id"), table_name="auth_sessions", schema="stax")
    op.drop_table("auth_sessions", schema="stax")
    op.drop_index("ix_audit_log_tenant_id_persona_id", table_name="audit_log", schema="stax")
    op.drop_table("audit_log", schema="stax")
    op.drop_index(
        "ix_ai_conversations_tenant_id_persona_id", table_name="ai_conversations", schema="stax"
    )
    op.drop_table("ai_conversations", schema="stax")
    op.drop_table("users", schema="stax")
    op.drop_index("ix_teams_tenant_id_persona_id", table_name="teams", schema="stax")
    op.drop_table("teams", schema="stax")
    op.drop_index("ix_tags_tenant_id_persona_id", table_name="tags", schema="stax")
    op.drop_table("tags", schema="stax")
    op.drop_table("settings", schema="stax")
    op.drop_index(op.f("ix_magic_link_tokens_email"), table_name="magic_link_tokens", schema="stax")
    op.drop_table("magic_link_tokens", schema="stax")
