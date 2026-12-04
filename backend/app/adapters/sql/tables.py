"""ORM tables: the post-migration shape of the database (see alembic/versions).

The tables and columns are the ones the Next.js app created with Drizzle, moved
to Sane's conventions: varchar(36) ids, timezone-aware timestamps, plain-text
enums with CHECK constraints, and ``tenant_id`` + ``persona_id`` on the rows a
household owns. Identity (users, sessions, sign-in tokens) and instance
settings sit above tenancy, as in Sane.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    PrimaryKeyConstraint,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, TenantScopedMixin, new_uuid, utcnow

TZ = DateTime(timezone=True)
ID = String(36)
# jsonb on Postgres (as Drizzle made it), JSON text on SQLite.
Json = JSON().with_variant(JSONB(), "postgresql")


def _enum(column: str, values: tuple[str, ...]) -> CheckConstraint:
    quoted = ", ".join(f"'{v}'" for v in values)
    return CheckConstraint(f"{column} IN ({quoted})", name=column)


def _scope_index(table: str) -> Index:
    return Index(f"ix_{table}_tenant_id_persona_id", "tenant_id", "persona_id")


def _id() -> Mapped[str]:
    return mapped_column(ID, primary_key=True, default=new_uuid)


def _created() -> Mapped[dt.datetime]:
    return mapped_column(TZ, nullable=False, default=utcnow)


def _fk(target: str, ondelete: str | None = None, nullable: bool = True) -> Any:
    return mapped_column(ID, ForeignKey(target, ondelete=ondelete), nullable=nullable)


# Enum values, shared with the domain (see domain/models.py for their meaning).
ROLES = ("admin", "captain", "member")
PAYMENT_METHODS = ("venmo", "paypal", "cashapp", "zelle", "cash")
NOTIFY_PREFS = ("sms", "email", "both")
LIST_TYPES = ("master", "personal", "team")
PRIORITIES = ("p1", "p2", "p3")
PRIORITIZATION_MODELS = ("eisenhower", "triage")
TASK_STATUSES = ("backlog", "assigned", "in_progress", "done", "verified", "paid")
PAYMENT_STATUSES = ("pending", "sent", "confirmed")
DAY_SHEET_STATUSES = ("open", "sent", "paid")
SENT_VIA = ("sms", "email")
ROADMAP_STATUSES = ("proposed", "planned", "building", "shipped", "declined")
WORK_BLOCK_STATUSES = ("proposed", "accepted", "declined", "completed")
CLAIM_STATUSES = ("pending", "approved", "declined", "cancelled")
INVITE_STATUSES = ("invited", "accepted", "declined", "countered")
TASK_KINDS = ("chore", "opportunity", "work", "project", "pool")
AI_MESSAGE_ROLES = ("user", "assistant")
PROJECT_TYPES = ("project", "workday")
PROJECT_STATUSES = ("active", "done", "archived")
MEDIA_KINDS = ("photo", "video")
MEDIA_ROLES = ("instruction", "proof")


# ---------------------------------------------------------------- identity


class UserRow(Base):
    """People. Not tenant-scoped: like Sane's ``users``, identity sits above tenancy.

    ``role`` is the household role (admin, captain, member); in Sane it becomes
    the tenant membership's role.
    """

    __tablename__ = "users"
    __table_args__ = (
        _enum("role", ROLES),
        _enum("payment_method", PAYMENT_METHODS),
        _enum("notify_pref", NOTIFY_PREFS),
    )

    id: Mapped[str] = _id()
    name: Mapped[str | None] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(Text, unique=True)
    # Set the first time the person signs in; None means "added but never signed in".
    email_verified: Mapped[dt.datetime | None] = mapped_column(TZ)
    image: Mapped[str | None] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="member")
    phone: Mapped[str | None] = mapped_column(Text)
    payment_method: Mapped[str | None] = mapped_column(String(20))
    payment_handle: Mapped[str | None] = mapped_column(Text)
    notify_pref: Mapped[str] = mapped_column(String(20), nullable=False, default="email")
    google_tasks_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    deactivated_at: Mapped[dt.datetime | None] = mapped_column(TZ)
    created_at: Mapped[dt.datetime] = _created()


class SessionRow(Base):
    """Server-side sessions (Sane's model): only a SHA-256 of the token is stored."""

    __tablename__ = "auth_sessions"

    id: Mapped[str] = _id()
    user_id: Mapped[str] = mapped_column(
        ID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[dt.datetime] = mapped_column(TZ, nullable=False)
    user_agent: Mapped[str | None] = mapped_column(String(500))
    ip_address: Mapped[str | None] = mapped_column(String(45))
    created_at: Mapped[dt.datetime] = _created()


class MagicLinkRow(Base):
    """Single-use email sign-in tokens, stored hashed (Sane's model)."""

    __tablename__ = "magic_link_tokens"

    id: Mapped[str] = _id()
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[dt.datetime] = mapped_column(TZ, nullable=False)
    used_at: Mapped[dt.datetime | None] = mapped_column(TZ)
    created_at: Mapped[dt.datetime] = _created()


class SettingRow(Base):
    """Instance settings (the in-app Anthropic key, demo markers). Not tenant-scoped."""

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[dt.datetime] = mapped_column(TZ, nullable=False, default=utcnow)


class PushSubRow(Base):
    """A browser's Web Push subscription. Belongs to a person, not a household."""

    __tablename__ = "push_subs"

    id: Mapped[str] = _id()
    user_id: Mapped[str] = _fk("users.id", "CASCADE", nullable=False)
    endpoint: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    keys_p256dh: Mapped[str] = mapped_column(Text, nullable=False)
    keys_auth: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[dt.datetime] = _created()


class GoogleSyncRow(Base):
    """Reserved for Google Tasks/Calendar sync (planned; nothing writes it yet)."""

    __tablename__ = "google_sync"

    user_id: Mapped[str] = mapped_column(
        ID, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    google_tasklist_id: Mapped[str | None] = mapped_column(Text)
    google_calendar_connected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    refresh_token_encrypted: Mapped[str | None] = mapped_column(Text)
    last_synced_at: Mapped[dt.datetime | None] = mapped_column(TZ)


# ---------------------------------------------------------------- household


class InviteRow(Base, TenantScopedMixin):
    """A pending invitation into the household, by email or by link token."""

    __tablename__ = "invites"
    __table_args__ = (
        _enum("role", ROLES),
        _enum("payment_method", PAYMENT_METHODS),
        _scope_index("invites"),
    )

    id: Mapped[str] = _id()
    email: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(Text)
    name: Mapped[str | None] = mapped_column(Text)
    # Stored as issued (it is in the invite link). Never logged.
    token: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="member")
    payment_method: Mapped[str | None] = mapped_column(String(20))
    payment_handle: Mapped[str | None] = mapped_column(Text)
    invited_by: Mapped[str] = _fk("users.id", nullable=False)
    expires_at: Mapped[dt.datetime] = mapped_column(TZ, nullable=False)
    accepted_at: Mapped[dt.datetime | None] = mapped_column(TZ)
    accepted_by_user_id: Mapped[str | None] = _fk("users.id")
    created_at: Mapped[dt.datetime] = _created()


class TeamRow(Base, TenantScopedMixin):
    __tablename__ = "teams"

    id: Mapped[str] = _id()
    name: Mapped[str] = mapped_column(Text, nullable=False)
    # The built-in Family circle (chores, allowance).
    is_family: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[dt.datetime] = _created()


class TeamMemberRow(Base):
    __tablename__ = "team_members"
    __table_args__ = (PrimaryKeyConstraint("team_id", "user_id"),)

    team_id: Mapped[str] = _fk("teams.id", "CASCADE", nullable=False)
    user_id: Mapped[str] = _fk("users.id", "CASCADE", nullable=False)


class ListRow(Base, TenantScopedMixin):
    __tablename__ = "lists"
    __table_args__ = (_enum("type", LIST_TYPES), _scope_index("lists"))

    id: Mapped[str] = _id()
    name: Mapped[str] = mapped_column(Text, nullable=False)
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    owner_user_id: Mapped[str | None] = _fk("users.id", "CASCADE")
    team_id: Mapped[str | None] = _fk("teams.id", "CASCADE")
    created_at: Mapped[dt.datetime] = _created()


class TagRow(Base, TenantScopedMixin):
    __tablename__ = "tags"
    __table_args__ = (
        UniqueConstraint("tenant_id", "persona_id", "name", name="uq_tags_scope_name"),
        _scope_index("tags"),
    )

    id: Mapped[str] = _id()
    name: Mapped[str] = mapped_column(Text, nullable=False)
    color: Mapped[str] = mapped_column(Text, nullable=False, default="#6b7280")


class ProjectRow(Base, TenantScopedMixin):
    """A project (dependency-driven work) or a work day (a dated crew day)."""

    __tablename__ = "projects"
    __table_args__ = (
        _enum("type", PROJECT_TYPES),
        _enum("status", PROJECT_STATUSES),
        _scope_index("projects"),
    )

    id: Mapped[str] = _id()
    name: Mapped[str] = mapped_column(Text, nullable=False)
    type: Mapped[str] = mapped_column(String(20), nullable=False, default="project")
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    owner_user_id: Mapped[str] = _fk("users.id", "CASCADE", nullable=False)
    date: Mapped[dt.date | None] = mapped_column(Date)
    start_time: Mapped[dt.time | None] = mapped_column(Time)
    end_time: Mapped[dt.time | None] = mapped_column(Time)
    gcal_event_id: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = _created()
    updated_at: Mapped[dt.datetime] = mapped_column(TZ, nullable=False, default=utcnow)


class ProjectMemberRow(Base):
    __tablename__ = "project_members"
    __table_args__ = (
        Index("project_members_project_user_uq", "project_id", "user_id", unique=True),
        Index("project_members_project_team_uq", "project_id", "team_id", unique=True),
    )

    id: Mapped[str] = _id()
    project_id: Mapped[str] = _fk("projects.id", "CASCADE", nullable=False)
    user_id: Mapped[str | None] = _fk("users.id", "CASCADE")
    team_id: Mapped[str | None] = _fk("teams.id", "CASCADE")
    created_at: Mapped[dt.datetime] = _created()


class ProjectInviteRow(Base):
    __tablename__ = "project_invites"
    __table_args__ = (
        PrimaryKeyConstraint("project_id", "user_id"),
        _enum("status", INVITE_STATUSES),
    )

    project_id: Mapped[str] = _fk("projects.id", "CASCADE", nullable=False)
    user_id: Mapped[str] = _fk("users.id", "CASCADE", nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="invited")
    counter_date: Mapped[dt.date | None] = mapped_column(Date)
    counter_note: Mapped[str | None] = mapped_column(Text)
    responded_at: Mapped[dt.datetime | None] = mapped_column(TZ)
    created_at: Mapped[dt.datetime] = _created()


class TaskRow(Base, TenantScopedMixin):
    __tablename__ = "tasks"
    __table_args__ = (
        _enum("kind", TASK_KINDS),
        _enum("priority", PRIORITIES),
        _enum("status", TASK_STATUSES),
        _enum("prioritization_model", PRIORITIZATION_MODELS),
        _scope_index("tasks"),
    )

    id: Mapped[str] = _id()
    list_id: Mapped[str] = _fk("lists.id", "CASCADE", nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="work")
    category: Mapped[str | None] = mapped_column(Text)
    color: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="p2")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="backlog")
    value_cents: Mapped[int | None] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(Text, nullable=False, default="USD")
    due_date: Mapped[dt.date | None] = mapped_column(Date)
    recurrence_rule: Mapped[str | None] = mapped_column(Text)
    days_of_week: Mapped[list[int] | None] = mapped_column(Json)
    urgent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    prioritization_model: Mapped[str] = mapped_column(
        String(20), nullable=False, default="eisenhower"
    )
    delay_consequence: Mapped[str | None] = mapped_column(Text)
    quieted_on: Mapped[dt.date | None] = mapped_column(Date)
    project_id: Mapped[str | None] = _fk("projects.id", "SET NULL")
    # A worker's copy points at its master row; a recurrence spawn at the row it followed.
    source_task_id: Mapped[str | None] = mapped_column(ID)
    series_id: Mapped[str | None] = mapped_column(ID)
    assigned_to_user_id: Mapped[str | None] = _fk("users.id")
    assigned_team_id: Mapped[str | None] = _fk("teams.id")
    photo_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    photo_urls: Mapped[list[str]] = mapped_column(Json, nullable=False, default=list)
    completed_at: Mapped[dt.datetime | None] = mapped_column(TZ)
    completed_by_user_id: Mapped[str | None] = mapped_column(ID)
    verified_at: Mapped[dt.datetime | None] = mapped_column(TZ)
    deleted_at: Mapped[dt.datetime | None] = mapped_column(TZ)
    created_by: Mapped[str] = _fk("users.id", nullable=False)
    created_at: Mapped[dt.datetime] = _created()
    updated_at: Mapped[dt.datetime] = mapped_column(TZ, nullable=False, default=utcnow)


class TaskOccurrenceRow(Base, TenantScopedMixin):
    """One completed instance of a recurring task (for the patterns view)."""

    __tablename__ = "task_occurrences"

    id: Mapped[str] = _id()
    series_id: Mapped[str] = mapped_column(ID, nullable=False)
    task_id: Mapped[str] = _fk("tasks.id", "CASCADE", nullable=False)
    due_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    completed_at: Mapped[dt.datetime | None] = mapped_column(TZ)
    was_late: Mapped[bool] = mapped_column(Boolean, nullable=False)
    completed_by_user_id: Mapped[str | None] = _fk("users.id")
    created_at: Mapped[dt.datetime] = _created()


class TaskTagRow(Base):
    __tablename__ = "task_tags"
    __table_args__ = (PrimaryKeyConstraint("task_id", "tag_id"),)

    task_id: Mapped[str] = _fk("tasks.id", "CASCADE", nullable=False)
    tag_id: Mapped[str] = _fk("tags.id", "CASCADE", nullable=False)


class TaskDependencyRow(Base):
    __tablename__ = "task_dependencies"
    __table_args__ = (PrimaryKeyConstraint("task_id", "depends_on_task_id"),)

    task_id: Mapped[str] = _fk("tasks.id", "CASCADE", nullable=False)
    depends_on_task_id: Mapped[str] = _fk("tasks.id", "CASCADE", nullable=False)
    created_at: Mapped[dt.datetime] = _created()


class TaskMediaRow(Base, TenantScopedMixin):
    __tablename__ = "task_media"
    __table_args__ = (
        _enum("kind", MEDIA_KINDS),
        _enum("role", MEDIA_ROLES),
        _scope_index("task_media"),
    )

    id: Mapped[str] = _id()
    task_id: Mapped[str] = _fk("tasks.id", "CASCADE", nullable=False)
    uploader_id: Mapped[str] = _fk("users.id", nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    thumbnail_url: Mapped[str | None] = mapped_column(Text)
    caption: Mapped[str | None] = mapped_column(Text)
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[dt.datetime] = _created()


class TaskCommentRow(Base, TenantScopedMixin):
    __tablename__ = "task_comments"

    id: Mapped[str] = _id()
    task_id: Mapped[str] = _fk("tasks.id", "CASCADE", nullable=False)
    author_id: Mapped[str] = _fk("users.id", nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    media_ids: Mapped[list[str]] = mapped_column(Json, nullable=False, default=list)
    read_at: Mapped[dt.datetime | None] = mapped_column(TZ)
    created_at: Mapped[dt.datetime] = _created()


class SyncMapRow(Base):
    """Reserved for Google Tasks sync (planned; nothing writes it yet)."""

    __tablename__ = "sync_map"
    __table_args__ = (PrimaryKeyConstraint("task_id", "google_task_id"),)

    task_id: Mapped[str] = _fk("tasks.id", "CASCADE", nullable=False)
    google_task_id: Mapped[str] = mapped_column(Text, nullable=False)


class PaymentRow(Base, TenantScopedMixin):
    __tablename__ = "payments"
    __table_args__ = (
        _enum("method", PAYMENT_METHODS),
        _enum("status", PAYMENT_STATUSES),
        _scope_index("payments"),
    )

    id: Mapped[str] = _id()
    payer_id: Mapped[str] = _fk("users.id", nullable=False)
    payee_id: Mapped[str] = _fk("users.id", nullable=False)
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    method: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    external_note: Mapped[str | None] = mapped_column(Text)
    covers_task_ids: Mapped[list[str]] = mapped_column(Json, nullable=False, default=list)
    paid_at: Mapped[dt.datetime | None] = mapped_column(TZ)
    deleted_at: Mapped[dt.datetime | None] = mapped_column(TZ)
    created_at: Mapped[dt.datetime] = _created()


class DaySheetRow(Base, TenantScopedMixin):
    __tablename__ = "day_sheets"
    __table_args__ = (
        _enum("status", DAY_SHEET_STATUSES),
        _enum("sent_via", SENT_VIA),
        Index("day_sheets_user_date_idx", "user_id", "date", unique=True),
        _scope_index("day_sheets"),
    )

    id: Mapped[str] = _id()
    user_id: Mapped[str] = _fk("users.id", "CASCADE", nullable=False)
    date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    task_ids: Mapped[list[str]] = mapped_column(Json, nullable=False, default=list)
    total_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    sent_via: Mapped[str | None] = mapped_column(String(20))
    sent_at: Mapped[dt.datetime | None] = mapped_column(TZ)
    created_at: Mapped[dt.datetime] = _created()


class WorkBlockRow(Base, TenantScopedMixin):
    """Legacy scheduled blocks (superseded by work-day projects; kept for history)."""

    __tablename__ = "work_blocks"
    __table_args__ = (_enum("status", WORK_BLOCK_STATUSES), _scope_index("work_blocks"))

    id: Mapped[str] = _id()
    owner_id: Mapped[str] = _fk("users.id", nullable=False)
    assignee_user_id: Mapped[str | None] = _fk("users.id")
    assignee_team_id: Mapped[str | None] = _fk("teams.id")
    date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    start_time: Mapped[dt.time | None] = mapped_column(Time)
    end_time: Mapped[dt.time | None] = mapped_column(Time)
    task_ids: Mapped[list[str]] = mapped_column(Json, nullable=False, default=list)
    message: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="proposed")
    responded_at: Mapped[dt.datetime | None] = mapped_column(TZ)
    gcal_event_id_owner: Mapped[str | None] = mapped_column(Text)
    gcal_event_id_worker: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = _created()


class WorkDayInviteRow(Base):
    __tablename__ = "work_day_invites"
    __table_args__ = (
        PrimaryKeyConstraint("work_block_id", "user_id"),
        _enum("status", INVITE_STATUSES),
    )

    work_block_id: Mapped[str] = _fk("work_blocks.id", "CASCADE", nullable=False)
    user_id: Mapped[str] = _fk("users.id", "CASCADE", nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="invited")
    counter_date: Mapped[dt.date | None] = mapped_column(Date)
    counter_note: Mapped[str | None] = mapped_column(Text)
    responded_at: Mapped[dt.datetime | None] = mapped_column(TZ)
    created_at: Mapped[dt.datetime] = _created()


class PoolClaimRow(Base, TenantScopedMixin):
    __tablename__ = "pool_claims"
    __table_args__ = (_enum("status", CLAIM_STATUSES), _scope_index("pool_claims"))

    id: Mapped[str] = _id()
    claimer_user_id: Mapped[str] = _fk("users.id", "CASCADE", nullable=False)
    task_ids: Mapped[list[str]] = mapped_column(Json, nullable=False, default=list)
    message: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    response_message: Mapped[str | None] = mapped_column(Text)
    responded_at: Mapped[dt.datetime | None] = mapped_column(TZ)
    created_at: Mapped[dt.datetime] = _created()


class RoadmapItemRow(Base, TenantScopedMixin):
    __tablename__ = "roadmap_items"
    __table_args__ = (_enum("status", ROADMAP_STATUSES), _scope_index("roadmap_items"))

    id: Mapped[str] = _id()
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="proposed")
    created_by: Mapped[str | None] = _fk("users.id")
    created_at: Mapped[dt.datetime] = _created()


class RoadmapVoteRow(Base):
    __tablename__ = "roadmap_votes"
    __table_args__ = (PrimaryKeyConstraint("roadmap_item_id", "user_id"),)

    roadmap_item_id: Mapped[str] = _fk("roadmap_items.id", "CASCADE", nullable=False)
    user_id: Mapped[str] = _fk("users.id", "CASCADE", nullable=False)
    vote: Mapped[int] = mapped_column(Integer, nullable=False)  # +1 or -1


class AiConversationRow(Base, TenantScopedMixin):
    __tablename__ = "ai_conversations"

    id: Mapped[str] = _id()
    owner_user_id: Mapped[str] = _fk("users.id", "CASCADE", nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False, default="New chat")
    archived_at: Mapped[dt.datetime | None] = mapped_column(TZ)
    created_at: Mapped[dt.datetime] = _created()
    updated_at: Mapped[dt.datetime] = mapped_column(TZ, nullable=False, default=utcnow)


class AiMessageRow(Base):
    __tablename__ = "ai_messages"
    __table_args__ = (_enum("role", AI_MESSAGE_ROLES),)

    id: Mapped[str] = _id()
    conversation_id: Mapped[str] = _fk("ai_conversations.id", "CASCADE", nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    proposal: Mapped[list[dict[str, Any]] | None] = mapped_column(Json)
    committed_at: Mapped[dt.datetime | None] = mapped_column(TZ)
    created_at: Mapped[dt.datetime] = _created()


class AuditLogRow(Base, TenantScopedMixin):
    __tablename__ = "audit_log"

    id: Mapped[str] = _id()
    actor_id: Mapped[str | None] = _fk("users.id")
    action: Mapped[str] = mapped_column(Text, nullable=False)
    entity: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[str | None] = mapped_column(Text)
    meta: Mapped[dict[str, Any] | None] = mapped_column(Json)
    created_at: Mapped[dt.datetime] = _created()
