"""The Stax schema, on Sane's conventions.

Two starting points end at the same schema (the models in
``app.adapters.sql.tables``; ``tests/test_schema_matches_models.py`` and
``tests/test_migration.py`` check both):

* An empty database: every table is created.
* The Postgres database the Next.js app built with drizzle-kit (its migrations
  0000-0012): converted in place, keeping every row. Ids become varchar(36),
  timestamps become timestamptz (the old naive values were UTC), Postgres enum
  types become varchar with CHECK constraints, household rows gain
  ``tenant_id``/``persona_id`` (STAX_TENANT_ID / STAX_PERSONA_ID, default
  ``local``/``default``), constraints take Sane's names, and the server-side
  session tables are added. The Auth.js tables (accounts, sessions,
  verification_tokens) and Drizzle's own bookkeeping are left in place, unused,
  so nothing is lost; drop them once the Python sign-in has run for a while.

Revision ID: 0001
Revises:
Create Date: 2026-12-02
"""

from __future__ import annotations

import os

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TZ = sa.DateTime(timezone=True)
JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")

ID_COLUMNS: dict[str, tuple[str, ...]] = {
    "tags": ("id",),
    "teams": ("id",),
    "users": ("id",),
    "ai_conversations": ("id", "owner_user_id"),
    "audit_log": ("id", "actor_id"),
    "day_sheets": ("id", "user_id"),
    "google_sync": ("user_id",),
    "invites": ("id", "invited_by", "accepted_by_user_id"),
    "lists": ("id", "owner_user_id", "team_id"),
    "payments": ("id", "payer_id", "payee_id"),
    "pool_claims": ("id", "claimer_user_id"),
    "projects": ("id", "owner_user_id"),
    "push_subs": ("id", "user_id"),
    "roadmap_items": ("id", "created_by"),
    "team_members": ("team_id", "user_id"),
    "work_blocks": ("id", "owner_id", "assignee_user_id", "assignee_team_id"),
    "ai_messages": ("id", "conversation_id"),
    "project_invites": ("project_id", "user_id"),
    "project_members": ("id", "project_id", "user_id", "team_id"),
    "roadmap_votes": ("roadmap_item_id", "user_id"),
    "tasks": (
        "id",
        "list_id",
        "project_id",
        "source_task_id",
        "series_id",
        "assigned_to_user_id",
        "assigned_team_id",
        "completed_by_user_id",
        "created_by",
    ),
    "work_day_invites": ("work_block_id", "user_id"),
    "sync_map": ("task_id",),
    "task_comments": ("id", "task_id", "author_id"),
    "task_dependencies": ("task_id", "depends_on_task_id"),
    "task_media": ("id", "task_id", "uploader_id"),
    "task_occurrences": ("id", "series_id", "task_id", "completed_by_user_id"),
    "task_tags": ("task_id", "tag_id"),
}
TIMESTAMPS: dict[str, tuple[str, ...]] = {
    "settings": ("updated_at",),
    "teams": ("created_at",),
    "users": ("email_verified", "deactivated_at", "created_at"),
    "ai_conversations": ("archived_at", "created_at", "updated_at"),
    "audit_log": ("created_at",),
    "day_sheets": ("sent_at", "created_at"),
    "google_sync": ("last_synced_at",),
    "invites": ("expires_at", "accepted_at", "created_at"),
    "lists": ("created_at",),
    "payments": ("paid_at", "deleted_at", "created_at"),
    "pool_claims": ("responded_at", "created_at"),
    "projects": ("created_at", "updated_at"),
    "push_subs": ("created_at",),
    "roadmap_items": ("created_at",),
    "work_blocks": ("responded_at", "created_at"),
    "ai_messages": ("committed_at", "created_at"),
    "project_invites": ("responded_at", "created_at"),
    "project_members": ("created_at",),
    "tasks": ("completed_at", "verified_at", "deleted_at", "created_at", "updated_at"),
    "work_day_invites": ("responded_at", "created_at"),
    "task_comments": ("read_at", "created_at"),
    "task_dependencies": ("created_at",),
    "task_media": ("created_at",),
    "task_occurrences": ("completed_at", "created_at"),
}
SCOPED: tuple[str, ...] = (
    "tags",
    "teams",
    "ai_conversations",
    "audit_log",
    "day_sheets",
    "invites",
    "lists",
    "payments",
    "pool_claims",
    "projects",
    "roadmap_items",
    "work_blocks",
    "tasks",
    "task_comments",
    "task_media",
    "task_occurrences",
)

# (table, column, Drizzle enum type, default) for every enum column.
ENUM_COLUMNS: tuple[tuple[str, str, str, str | None], ...] = (
    ("users", "role", "role", "member"),
    ("users", "payment_method", "payment_method", None),
    ("users", "notify_pref", "notify_pref", "email"),
    ("invites", "role", "role", "member"),
    ("invites", "payment_method", "payment_method", None),
    ("lists", "type", "list_type", None),
    ("projects", "type", "project_type", "project"),
    ("projects", "status", "project_status", "active"),
    ("project_invites", "status", "invite_status", "invited"),
    ("tasks", "kind", "task_kind", "work"),
    ("tasks", "priority", "priority", "p2"),
    ("tasks", "status", "task_status", "backlog"),
    ("tasks", "prioritization_model", "prioritization_model", "eisenhower"),
    ("task_media", "kind", "media_kind", None),
    ("task_media", "role", "media_role", None),
    ("payments", "method", "payment_method", None),
    ("payments", "status", "payment_status", "pending"),
    ("day_sheets", "status", "day_sheet_status", "open"),
    ("day_sheets", "sent_via", "sent_via", None),
    ("work_blocks", "status", "work_block_status", "proposed"),
    ("work_day_invites", "status", "invite_status", "invited"),
    ("pool_claims", "status", "claim_status", "pending"),
    ("roadmap_items", "status", "roadmap_status", "proposed"),
    ("ai_messages", "role", "ai_message_role", None),
)

ENUM_VALUES: dict[str, tuple[str, ...]] = {
    "role": ("admin", "captain", "member"),
    "payment_method": ("venmo", "paypal", "cashapp", "zelle", "cash"),
    "notify_pref": ("sms", "email", "both"),
    "list_type": ("master", "personal", "team"),
    "priority": ("p1", "p2", "p3"),
    "prioritization_model": ("eisenhower", "triage"),
    "task_status": ("backlog", "assigned", "in_progress", "done", "verified", "paid"),
    "payment_status": ("pending", "sent", "confirmed"),
    "day_sheet_status": ("open", "sent", "paid"),
    "sent_via": ("sms", "email"),
    "roadmap_status": ("proposed", "planned", "building", "shipped", "declined"),
    "work_block_status": ("proposed", "accepted", "declined", "completed"),
    "claim_status": ("pending", "approved", "declined", "cancelled"),
    "invite_status": ("invited", "accepted", "declined", "countered"),
    "task_kind": ("chore", "opportunity", "work", "project", "pool"),
    "ai_message_role": ("user", "assistant"),
    "project_type": ("project", "workday"),
    "project_status": ("active", "done", "archived"),
    "media_kind": ("photo", "video"),
    "media_role": ("instruction", "proof"),
}

# Drizzle's unique constraints and their Sane names.
UNIQUE_RENAMES: tuple[tuple[str, str, str], ...] = (
    ("users", "users_email_unique", "uq_users_email"),
    ("push_subs", "push_subs_endpoint_unique", "uq_push_subs_endpoint"),
    ("invites", "invites_token_unique", "uq_invites_token"),
)


def upgrade() -> None:
    bind = op.get_bind()
    if "tasks" in sa.inspect(bind).get_table_names():
        if bind.dialect.name != "postgresql":
            raise RuntimeError("Only the Postgres database from the Next.js app can be adopted")
        _adopt_drizzle()
    else:
        _create()


def _create() -> None:
    op.create_table(
        "magic_link_tokens",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_magic_link_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_magic_link_tokens_token_hash")),
    )
    with op.batch_alter_table("magic_link_tokens", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_magic_link_tokens_email"), ["email"], unique=False)

    op.create_table(
        "settings",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_settings")),
    )
    op.create_table(
        "tags",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("color", sa.Text(), nullable=False),
        sa.Column("tenant_id", sa.String(length=100), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tags")),
        sa.UniqueConstraint("tenant_id", "persona_id", "name", name="uq_tags_scope_name"),
    )
    with op.batch_alter_table("tags", schema=None) as batch_op:
        batch_op.create_index(
            "ix_tags_tenant_id_persona_id", ["tenant_id", "persona_id"], unique=False
        )

    op.create_table(
        "teams",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("is_family", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=100), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_teams")),
    )
    with op.batch_alter_table("teams", schema=None) as batch_op:
        batch_op.create_index(
            "ix_teams_tenant_id_persona_id", ["tenant_id", "persona_id"], unique=False
        )

    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), nullable=False),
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
    )
    op.create_table(
        "ai_conversations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("owner_user_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=100), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["users.id"],
            name=op.f("fk_ai_conversations_owner_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_conversations")),
    )
    with op.batch_alter_table("ai_conversations", schema=None) as batch_op:
        batch_op.create_index(
            "ix_ai_conversations_tenant_id_persona_id", ["tenant_id", "persona_id"], unique=False
        )

    op.create_table(
        "audit_log",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("actor_id", sa.String(length=36), nullable=True),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("entity", sa.Text(), nullable=False),
        sa.Column("entity_id", sa.Text(), nullable=True),
        sa.Column(
            "meta",
            JSON,
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=100), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_id"], ["users.id"], name=op.f("fk_audit_log_actor_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_log")),
    )
    with op.batch_alter_table("audit_log", schema=None) as batch_op:
        batch_op.create_index(
            "ix_audit_log_tenant_id_persona_id", ["tenant_id", "persona_id"], unique=False
        )

    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_agent", sa.String(length=500), nullable=True),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_auth_sessions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_auth_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_auth_sessions_token_hash")),
    )
    with op.batch_alter_table("auth_sessions", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_auth_sessions_user_id"), ["user_id"], unique=False)

    op.create_table(
        "day_sheets",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column(
            "task_ids",
            JSON,
            nullable=False,
        ),
        sa.Column("total_cents", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("sent_via", sa.String(length=20), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=100), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.CheckConstraint("sent_via IN ('sms', 'email')", name=op.f("ck_day_sheets_sent_via")),
        sa.CheckConstraint("status IN ('open', 'sent', 'paid')", name=op.f("ck_day_sheets_status")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_day_sheets_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_day_sheets")),
    )
    with op.batch_alter_table("day_sheets", schema=None) as batch_op:
        batch_op.create_index("day_sheets_user_date_idx", ["user_id", "date"], unique=True)
        batch_op.create_index(
            "ix_day_sheets_tenant_id_persona_id", ["tenant_id", "persona_id"], unique=False
        )

    op.create_table(
        "google_sync",
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("google_tasklist_id", sa.Text(), nullable=True),
        sa.Column("google_calendar_connected", sa.Boolean(), nullable=False),
        sa.Column("refresh_token_encrypted", sa.Text(), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_google_sync_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_google_sync")),
    )
    op.create_table(
        "invites",
        sa.Column("id", sa.String(length=36), nullable=False),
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
        sa.Column("tenant_id", sa.String(length=100), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.CheckConstraint(
            "payment_method IN ('venmo', 'paypal', 'cashapp', 'zelle', 'cash')",
            name=op.f("ck_invites_payment_method"),
        ),
        sa.CheckConstraint("role IN ('admin', 'captain', 'member')", name=op.f("ck_invites_role")),
        sa.ForeignKeyConstraint(
            ["accepted_by_user_id"], ["users.id"], name=op.f("fk_invites_accepted_by_user_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["invited_by"], ["users.id"], name=op.f("fk_invites_invited_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invites")),
        sa.UniqueConstraint("token", name=op.f("uq_invites_token")),
    )
    with op.batch_alter_table("invites", schema=None) as batch_op:
        batch_op.create_index(
            "ix_invites_tenant_id_persona_id", ["tenant_id", "persona_id"], unique=False
        )

    op.create_table(
        "lists",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("type", sa.String(length=20), nullable=False),
        sa.Column("owner_user_id", sa.String(length=36), nullable=True),
        sa.Column("team_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=100), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.CheckConstraint("type IN ('master', 'personal', 'team')", name=op.f("ck_lists_type")),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["users.id"],
            name=op.f("fk_lists_owner_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["team_id"], ["teams.id"], name=op.f("fk_lists_team_id_teams"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lists")),
    )
    with op.batch_alter_table("lists", schema=None) as batch_op:
        batch_op.create_index(
            "ix_lists_tenant_id_persona_id", ["tenant_id", "persona_id"], unique=False
        )

    op.create_table(
        "payments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("payer_id", sa.String(length=36), nullable=False),
        sa.Column("payee_id", sa.String(length=36), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("method", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("external_note", sa.Text(), nullable=True),
        sa.Column(
            "covers_task_ids",
            JSON,
            nullable=False,
        ),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=100), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.CheckConstraint(
            "method IN ('venmo', 'paypal', 'cashapp', 'zelle', 'cash')",
            name=op.f("ck_payments_method"),
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'sent', 'confirmed')", name=op.f("ck_payments_status")
        ),
        sa.ForeignKeyConstraint(
            ["payee_id"], ["users.id"], name=op.f("fk_payments_payee_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["payer_id"], ["users.id"], name=op.f("fk_payments_payer_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payments")),
    )
    with op.batch_alter_table("payments", schema=None) as batch_op:
        batch_op.create_index(
            "ix_payments_tenant_id_persona_id", ["tenant_id", "persona_id"], unique=False
        )

    op.create_table(
        "pool_claims",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("claimer_user_id", sa.String(length=36), nullable=False),
        sa.Column(
            "task_ids",
            JSON,
            nullable=False,
        ),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("response_message", sa.Text(), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=100), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'declined', 'cancelled')",
            name=op.f("ck_pool_claims_status"),
        ),
        sa.ForeignKeyConstraint(
            ["claimer_user_id"],
            ["users.id"],
            name=op.f("fk_pool_claims_claimer_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pool_claims")),
    )
    with op.batch_alter_table("pool_claims", schema=None) as batch_op:
        batch_op.create_index(
            "ix_pool_claims_tenant_id_persona_id", ["tenant_id", "persona_id"], unique=False
        )

    op.create_table(
        "projects",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("type", sa.String(length=20), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("owner_user_id", sa.String(length=36), nullable=False),
        sa.Column("date", sa.Date(), nullable=True),
        sa.Column("start_time", sa.Time(), nullable=True),
        sa.Column("end_time", sa.Time(), nullable=True),
        sa.Column("gcal_event_id", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=100), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.CheckConstraint(
            "status IN ('active', 'done', 'archived')", name=op.f("ck_projects_status")
        ),
        sa.CheckConstraint("type IN ('project', 'workday')", name=op.f("ck_projects_type")),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["users.id"],
            name=op.f("fk_projects_owner_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_projects")),
    )
    with op.batch_alter_table("projects", schema=None) as batch_op:
        batch_op.create_index(
            "ix_projects_tenant_id_persona_id", ["tenant_id", "persona_id"], unique=False
        )

    op.create_table(
        "push_subs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("endpoint", sa.Text(), nullable=False),
        sa.Column("keys_p256dh", sa.Text(), nullable=False),
        sa.Column("keys_auth", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_push_subs_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_push_subs")),
        sa.UniqueConstraint("endpoint", name=op.f("uq_push_subs_endpoint")),
    )
    op.create_table(
        "roadmap_items",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=100), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.CheckConstraint(
            "status IN ('proposed', 'planned', 'building', 'shipped', 'declined')",
            name=op.f("ck_roadmap_items_status"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_roadmap_items_created_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roadmap_items")),
    )
    with op.batch_alter_table("roadmap_items", schema=None) as batch_op:
        batch_op.create_index(
            "ix_roadmap_items_tenant_id_persona_id", ["tenant_id", "persona_id"], unique=False
        )

    op.create_table(
        "team_members",
        sa.Column("team_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["team_id"],
            ["teams.id"],
            name=op.f("fk_team_members_team_id_teams"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_team_members_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("team_id", "user_id", name=op.f("pk_team_members")),
    )
    op.create_table(
        "work_blocks",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=False),
        sa.Column("assignee_user_id", sa.String(length=36), nullable=True),
        sa.Column("assignee_team_id", sa.String(length=36), nullable=True),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=True),
        sa.Column("end_time", sa.Time(), nullable=True),
        sa.Column(
            "task_ids",
            JSON,
            nullable=False,
        ),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("gcal_event_id_owner", sa.Text(), nullable=True),
        sa.Column("gcal_event_id_worker", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=100), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.CheckConstraint(
            "status IN ('proposed', 'accepted', 'declined', 'completed')",
            name=op.f("ck_work_blocks_status"),
        ),
        sa.ForeignKeyConstraint(
            ["assignee_team_id"], ["teams.id"], name=op.f("fk_work_blocks_assignee_team_id_teams")
        ),
        sa.ForeignKeyConstraint(
            ["assignee_user_id"], ["users.id"], name=op.f("fk_work_blocks_assignee_user_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name=op.f("fk_work_blocks_owner_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_work_blocks")),
    )
    with op.batch_alter_table("work_blocks", schema=None) as batch_op:
        batch_op.create_index(
            "ix_work_blocks_tenant_id_persona_id", ["tenant_id", "persona_id"], unique=False
        )

    op.create_table(
        "ai_messages",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "proposal",
            JSON,
            nullable=True,
        ),
        sa.Column("committed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('user', 'assistant')", name=op.f("ck_ai_messages_role")),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["ai_conversations.id"],
            name=op.f("fk_ai_messages_conversation_id_ai_conversations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_messages")),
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
            ["projects.id"],
            name=op.f("fk_project_invites_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_project_invites_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("project_id", "user_id", name=op.f("pk_project_invites")),
    )
    op.create_table(
        "project_members",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=True),
        sa.Column("team_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_project_members_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["team_id"],
            ["teams.id"],
            name=op.f("fk_project_members_team_id_teams"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_project_members_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_project_members")),
    )
    with op.batch_alter_table("project_members", schema=None) as batch_op:
        batch_op.create_index(
            "project_members_project_team_uq", ["project_id", "team_id"], unique=True
        )
        batch_op.create_index(
            "project_members_project_user_uq", ["project_id", "user_id"], unique=True
        )

    op.create_table(
        "roadmap_votes",
        sa.Column("roadmap_item_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("vote", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["roadmap_item_id"],
            ["roadmap_items.id"],
            name=op.f("fk_roadmap_votes_roadmap_item_id_roadmap_items"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_roadmap_votes_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("roadmap_item_id", "user_id", name=op.f("pk_roadmap_votes")),
    )
    op.create_table(
        "tasks",
        sa.Column("id", sa.String(length=36), nullable=False),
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
            JSON,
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
            JSON,
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=100), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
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
            ["assigned_team_id"], ["teams.id"], name=op.f("fk_tasks_assigned_team_id_teams")
        ),
        sa.ForeignKeyConstraint(
            ["assigned_to_user_id"], ["users.id"], name=op.f("fk_tasks_assigned_to_user_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_tasks_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["list_id"], ["lists.id"], name=op.f("fk_tasks_list_id_lists"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_tasks_project_id_projects"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tasks")),
    )
    with op.batch_alter_table("tasks", schema=None) as batch_op:
        batch_op.create_index(
            "ix_tasks_tenant_id_persona_id", ["tenant_id", "persona_id"], unique=False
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
            ["users.id"],
            name=op.f("fk_work_day_invites_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["work_block_id"],
            ["work_blocks.id"],
            name=op.f("fk_work_day_invites_work_block_id_work_blocks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("work_block_id", "user_id", name=op.f("pk_work_day_invites")),
    )
    op.create_table(
        "sync_map",
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("google_task_id", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["task_id"], ["tasks.id"], name=op.f("fk_sync_map_task_id_tasks"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("task_id", "google_task_id", name=op.f("pk_sync_map")),
    )
    op.create_table(
        "task_comments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("author_id", sa.String(length=36), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "media_ids",
            JSON,
            nullable=False,
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=100), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.ForeignKeyConstraint(
            ["author_id"], ["users.id"], name=op.f("fk_task_comments_author_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["tasks.id"],
            name=op.f("fk_task_comments_task_id_tasks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_task_comments")),
    )
    with op.batch_alter_table("task_comments", schema=None) as batch_op:
        batch_op.create_index(
            "ix_task_comments_tenant_id_persona_id", ["tenant_id", "persona_id"], unique=False
        )

    op.create_table(
        "task_dependencies",
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("depends_on_task_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["depends_on_task_id"],
            ["tasks.id"],
            name=op.f("fk_task_dependencies_depends_on_task_id_tasks"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["tasks.id"],
            name=op.f("fk_task_dependencies_task_id_tasks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("task_id", "depends_on_task_id", name=op.f("pk_task_dependencies")),
    )
    op.create_table(
        "task_media",
        sa.Column("id", sa.String(length=36), nullable=False),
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
        sa.Column("tenant_id", sa.String(length=100), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.CheckConstraint("kind IN ('photo', 'video')", name=op.f("ck_task_media_kind")),
        sa.CheckConstraint("role IN ('instruction', 'proof')", name=op.f("ck_task_media_role")),
        sa.ForeignKeyConstraint(
            ["task_id"], ["tasks.id"], name=op.f("fk_task_media_task_id_tasks"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["uploader_id"], ["users.id"], name=op.f("fk_task_media_uploader_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_task_media")),
    )
    with op.batch_alter_table("task_media", schema=None) as batch_op:
        batch_op.create_index(
            "ix_task_media_tenant_id_persona_id", ["tenant_id", "persona_id"], unique=False
        )

    op.create_table(
        "task_occurrences",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("series_id", sa.String(length=36), nullable=False),
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("was_late", sa.Boolean(), nullable=False),
        sa.Column("completed_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=100), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.ForeignKeyConstraint(
            ["completed_by_user_id"],
            ["users.id"],
            name=op.f("fk_task_occurrences_completed_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["tasks.id"],
            name=op.f("fk_task_occurrences_task_id_tasks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_task_occurrences")),
    )
    with op.batch_alter_table("task_occurrences", schema=None) as batch_op:
        batch_op.create_index(
            "ix_task_occurrences_tenant_id_persona_id", ["tenant_id", "persona_id"], unique=False
        )

    op.create_table(
        "task_tags",
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("tag_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["tag_id"], ["tags.id"], name=op.f("fk_task_tags_tag_id_tags"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["task_id"], ["tasks.id"], name=op.f("fk_task_tags_task_id_tasks"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("task_id", "tag_id", name=op.f("pk_task_tags")),
    )


def _check_id_lengths() -> None:
    bind = op.get_bind()
    for table, cols in ID_COLUMNS.items():
        for col in cols:
            too_long = bind.execute(
                sa.text(f'SELECT count(*) FROM "{table}" WHERE length("{col}") > 36')
            ).scalar()
            if too_long:
                raise RuntimeError(
                    f"{too_long} row(s) in {table}.{col} are longer than 36 characters; "
                    "fix them before running this migration"
                )


def _rename_keys() -> None:
    """Give primary and foreign keys Sane's names (pk_<table>, fk_<table>_<col>_<ref>)."""
    bind = op.get_bind()
    rows = bind.execute(
        sa.text(
            """
            SELECT c.conname, c.contype, t.relname AS tbl, r.relname AS ref,
                   (SELECT a.attname FROM pg_attribute a
                     WHERE a.attrelid = c.conrelid AND a.attnum = c.conkey[1]) AS col0
              FROM pg_constraint c
              JOIN pg_class t ON t.oid = c.conrelid
              JOIN pg_namespace n ON n.oid = t.relnamespace
              LEFT JOIN pg_class r ON r.oid = c.confrelid
             WHERE n.nspname = current_schema() AND c.contype IN ('p', 'f')
            """
        )
    ).fetchall()
    managed = set(ID_COLUMNS) | set(TIMESTAMPS) | {"sync_map"}
    for name, kind, table, ref, col0 in rows:
        if table not in managed:
            continue
        new = f"pk_{table}" if kind == "p" else f"fk_{table}_{col0}_{ref}"
        if new != name:
            op.execute(f'ALTER TABLE "{table}" RENAME CONSTRAINT "{name}" TO "{new}"')


def _adopt_drizzle() -> None:
    tenant = os.environ.get("STAX_TENANT_ID", "local")
    persona = os.environ.get("STAX_PERSONA_ID", "default")
    _check_id_lengths()

    # Enums -> varchar(20) + CHECK, then drop the enum types.
    for table, col, enum, default in ENUM_COLUMNS:
        op.execute(f'ALTER TABLE "{table}" ALTER COLUMN "{col}" DROP DEFAULT')
        op.execute(
            f'ALTER TABLE "{table}" ALTER COLUMN "{col}" TYPE varchar(20) USING "{col}"::text'
        )
        if default is not None:
            op.execute(f'ALTER TABLE "{table}" ALTER COLUMN "{col}" SET DEFAULT \'{default}\'')
        values = ", ".join(f"'{v}'" for v in ENUM_VALUES[enum])
        op.create_check_constraint(col, table, f"{col} IN ({values})")
    for enum in ENUM_VALUES:
        op.execute(f'DROP TYPE IF EXISTS "{enum}"')

    # Ids -> varchar(36); the referenced tables first, so foreign keys keep matching.
    for table, cols in ID_COLUMNS.items():
        for col in cols:
            op.execute(f'ALTER TABLE "{table}" ALTER COLUMN "{col}" TYPE varchar(36)')

    # Naive timestamps (written as UTC) -> timestamptz.
    for table, cols in TIMESTAMPS.items():
        for col in cols:
            op.execute(
                f'ALTER TABLE "{table}" ALTER COLUMN "{col}" TYPE timestamptz '
                f"USING \"{col}\" AT TIME ZONE 'UTC'"
            )

    # Household rows join the standalone tenant + persona.
    for table in SCOPED:
        op.add_column(table, sa.Column("tenant_id", sa.String(100), nullable=True))
        op.add_column(table, sa.Column("persona_id", sa.String(100), nullable=True))
        op.execute(
            sa.text(f'UPDATE "{table}" SET tenant_id = :t, persona_id = :p').bindparams(
                t=tenant, p=persona
            )
        )
        op.alter_column(table, "tenant_id", nullable=False)
        op.alter_column(table, "persona_id", nullable=False)
        op.create_index(f"ix_{table}_tenant_id_persona_id", table, ["tenant_id", "persona_id"])

    # Tag names were unique across the install; now within a household.
    op.drop_constraint("tags_name_unique", "tags", type_="unique")
    op.create_unique_constraint("uq_tags_scope_name", "tags", ["tenant_id", "persona_id", "name"])
    for table, old, new in UNIQUE_RENAMES:
        op.execute(f'ALTER TABLE "{table}" RENAME CONSTRAINT "{old}" TO "{new}"')
    _rename_keys()

    # "Signed in at least once" used to mean "has an Auth.js account row".
    op.execute(
        "UPDATE users SET email_verified = created_at "
        "WHERE email_verified IS NULL AND id IN (SELECT user_id FROM accounts)"
    )

    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", TZ, nullable=False),
        sa.Column("user_agent", sa.String(500)),
        sa.Column("ip_address", sa.String(45)),
        sa.Column("created_at", TZ, nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_auth_sessions_user_id_users", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_auth_sessions"),
        sa.UniqueConstraint("token_hash", name="uq_auth_sessions_token_hash"),
    )
    op.create_index("ix_auth_sessions_user_id", "auth_sessions", ["user_id"])
    op.create_table(
        "magic_link_tokens",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", TZ, nullable=False),
        sa.Column("used_at", TZ),
        sa.Column("created_at", TZ, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_magic_link_tokens"),
        sa.UniqueConstraint("token_hash", name="uq_magic_link_tokens_token_hash"),
    )
    op.create_index("ix_magic_link_tokens_email", "magic_link_tokens", ["email"])


def downgrade() -> None:
    """Drops everything. Only for a database this migration created from empty."""
    op.drop_table("task_tags")
    with op.batch_alter_table("task_occurrences", schema=None) as batch_op:
        batch_op.drop_index("ix_task_occurrences_tenant_id_persona_id")

    op.drop_table("task_occurrences")
    with op.batch_alter_table("task_media", schema=None) as batch_op:
        batch_op.drop_index("ix_task_media_tenant_id_persona_id")

    op.drop_table("task_media")
    op.drop_table("task_dependencies")
    with op.batch_alter_table("task_comments", schema=None) as batch_op:
        batch_op.drop_index("ix_task_comments_tenant_id_persona_id")

    op.drop_table("task_comments")
    op.drop_table("sync_map")
    op.drop_table("work_day_invites")
    with op.batch_alter_table("tasks", schema=None) as batch_op:
        batch_op.drop_index("ix_tasks_tenant_id_persona_id")

    op.drop_table("tasks")
    op.drop_table("roadmap_votes")
    with op.batch_alter_table("project_members", schema=None) as batch_op:
        batch_op.drop_index("project_members_project_user_uq")
        batch_op.drop_index("project_members_project_team_uq")

    op.drop_table("project_members")
    op.drop_table("project_invites")
    op.drop_table("ai_messages")
    with op.batch_alter_table("work_blocks", schema=None) as batch_op:
        batch_op.drop_index("ix_work_blocks_tenant_id_persona_id")

    op.drop_table("work_blocks")
    op.drop_table("team_members")
    with op.batch_alter_table("roadmap_items", schema=None) as batch_op:
        batch_op.drop_index("ix_roadmap_items_tenant_id_persona_id")

    op.drop_table("roadmap_items")
    op.drop_table("push_subs")
    with op.batch_alter_table("projects", schema=None) as batch_op:
        batch_op.drop_index("ix_projects_tenant_id_persona_id")

    op.drop_table("projects")
    with op.batch_alter_table("pool_claims", schema=None) as batch_op:
        batch_op.drop_index("ix_pool_claims_tenant_id_persona_id")

    op.drop_table("pool_claims")
    with op.batch_alter_table("payments", schema=None) as batch_op:
        batch_op.drop_index("ix_payments_tenant_id_persona_id")

    op.drop_table("payments")
    with op.batch_alter_table("lists", schema=None) as batch_op:
        batch_op.drop_index("ix_lists_tenant_id_persona_id")

    op.drop_table("lists")
    with op.batch_alter_table("invites", schema=None) as batch_op:
        batch_op.drop_index("ix_invites_tenant_id_persona_id")

    op.drop_table("invites")
    op.drop_table("google_sync")
    with op.batch_alter_table("day_sheets", schema=None) as batch_op:
        batch_op.drop_index("ix_day_sheets_tenant_id_persona_id")
        batch_op.drop_index("day_sheets_user_date_idx")

    op.drop_table("day_sheets")
    with op.batch_alter_table("auth_sessions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_auth_sessions_user_id"))

    op.drop_table("auth_sessions")
    with op.batch_alter_table("audit_log", schema=None) as batch_op:
        batch_op.drop_index("ix_audit_log_tenant_id_persona_id")

    op.drop_table("audit_log")
    with op.batch_alter_table("ai_conversations", schema=None) as batch_op:
        batch_op.drop_index("ix_ai_conversations_tenant_id_persona_id")

    op.drop_table("ai_conversations")
    op.drop_table("users")
    with op.batch_alter_table("teams", schema=None) as batch_op:
        batch_op.drop_index("ix_teams_tenant_id_persona_id")

    op.drop_table("teams")
    with op.batch_alter_table("tags", schema=None) as batch_op:
        batch_op.drop_index("ix_tags_tenant_id_persona_id")

    op.drop_table("tags")
    op.drop_table("settings")
    with op.batch_alter_table("magic_link_tokens", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_magic_link_tokens_email"))

    op.drop_table("magic_link_tokens")
