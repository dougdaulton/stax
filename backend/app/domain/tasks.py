"""The admin's task list: create, edit, complete, recur, label, quiet, import, and read.

Ported from the Next.js app's ``app/(app)/tasks/actions.ts``,
``tasks/import/actions.ts`` and ``lib/task-queries.ts``. Every mutation here is
admin-only (the old ``ownerOnly`` gate) and only touches a task the admin
"owns": one they created, or one on a list they own. Reads that other people
may make (the matrix, a worker's own task) say so where they are defined.

Validation lives here, not in the HTTP layer, so the screens keep showing the
same messages they showed when zod did it ("Title is required", "Invalid
status", ...).
"""

from __future__ import annotations

import re
import uuid
from calendar import monthrange
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Protocol

from .clock import Clock
from .errors import AdminRequired, NotFound, StaxError, ValidationFailed
from .models import Principal, Scope
from .ports import AuditLog
from .rules import (
    DELAY_CONSEQUENCE_ERROR,
    DELAY_CONSEQUENCE_ERROR_KEY,
    PRIORITIES,
    PRIORITIZATION_MODELS,
    RECURRENCE_RULES,
    TASK_COLORS,
    TASK_KINDS,
    TASK_STATUSES,
    Quadrant,
    QuickAdd,
    as_recurrence,
    next_due_date,
    parse_quick_add,
    requires_delay_consequence,
)
from .task_view import Tag, TaskView

ADMIN_ONLY = "Only an admin can do that"
NOT_FOUND = "Task not found"
BULK_MAX = 500
IMPORT_MAX = 100
DEFAULT_TAG_COLOR = "#6b7280"
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# ---------------------------------------------------------------- records


@dataclass(frozen=True)
class TaskRecord:
    """The columns the task rules read (the raw row, not the screen's view)."""

    id: str
    list_id: str
    title: str
    notes: str | None
    kind: str
    category: str | None
    color: str | None
    priority: str
    status: str
    value_cents: int | None
    due_date: date | None
    recurrence_rule: str | None
    days_of_week: list[int] | None
    urgent: bool
    prioritization_model: str
    delay_consequence: str | None
    photo_required: bool
    series_id: str | None
    source_task_id: str | None
    assigned_to_user_id: str | None
    completed_at: datetime | None
    verified_at: datetime | None
    created_by: str
    project_id: str | None = None
    assigned_team_id: str | None = None
    created_at: datetime | None = None


@dataclass
class NewTask:
    """A row to insert. ``id`` is set when the caller needs it up front (series id)."""

    list_id: str
    title: str
    created_by: str
    id: str | None = None
    status: str = "backlog"
    notes: str | None = None
    kind: str = "work"
    category: str | None = None
    color: str | None = None
    priority: str = "p2"
    value_cents: int | None = None
    due_date: date | None = None
    recurrence_rule: str | None = None
    days_of_week: list[int] | None = None
    urgent: bool = False
    prioritization_model: str = "eisenhower"
    delay_consequence: str | None = None
    photo_required: bool = False
    source_task_id: str | None = None
    series_id: str | None = None
    project_id: str | None = None


@dataclass(frozen=True)
class Occurrence:
    """One completed instance of a recurring series (feeds /patterns)."""

    series_id: str
    task_id: str
    due_date: date
    completed_at: datetime
    was_late: bool
    completed_by_user_id: str


@dataclass(frozen=True)
class TaskFilters:
    """The /tasks filter bar. ``status`` is a status, "open" (not closed) or "all"."""

    status: str = "open"
    priority: str | None = None
    category: str | None = None
    tag: str | None = None
    search: str | None = None
    needs_assignment: bool = False
    sort: str = "score"  # score | due | created | value


@dataclass(frozen=True)
class UnfiledTask:
    id: str
    title: str
    status: str


@dataclass(frozen=True)
class ImportRow:
    title: str
    category: str | None
    priority: str
    value_cents: int | None
    tags: list[str]
    due_date: date | None
    recurrence: str | None
    kind: str


@dataclass(frozen=True)
class SeriesHead:
    """The newest row of a recurring series: its title and assignee stand for the series."""

    series_id: str
    title: str
    assignee_name: str | None
    created_at: datetime


@dataclass(frozen=True)
class OccurrenceRow:
    id: str
    series_id: str
    due_date: date
    was_late: bool


@dataclass(frozen=True)
class PatternSeries:
    series_id: str
    title: str
    assignee_name: str | None
    occurrences: list[OccurrenceRow]
    on_time_count: int
    total: int


@dataclass(frozen=True)
class CalEvent:
    date: date
    type: str  # workday | task
    id: str
    title: str
    href: str
    value_cents: int | None


@dataclass(frozen=True)
class DatedItem:
    """A dated work day or task, before it becomes a calendar event."""

    id: str
    title: str
    date: date
    value_cents: int | None = None


QUADRANTS: tuple[Quadrant, ...] = ("do-now", "schedule", "delegate", "drop")


@dataclass
class MatrixView:
    model: str
    quadrants: dict[str, list[TaskView]] = field(default_factory=dict)


# ---------------------------------------------------------------- port


class SeriesAssigner(Protocol):
    """Hands a series' next instance to whoever had the last one (the crew rules)."""

    async def assign_series_instance(
        self,
        scope: Scope,
        *,
        task_id: str,
        user_id: str | None,
        team_id: str | None,
        assigned_by: str,
    ) -> bool:
        """Assign as ``assigned_by`` would; False when it can't (assignee gone, no admin)."""
        ...


class TaskRepository(Protocol):
    """What the task rules need from storage. Rows are always the caller's scope's."""

    async def find(self, scope: Scope, task_id: str) -> TaskRecord | None:
        """A task that isn't soft-deleted."""
        ...

    async def owns_list(self, scope: Scope, user_id: str, list_id: str) -> bool: ...

    async def master_list_id(self, scope: Scope, owner_id: str) -> str | None: ...

    async def ensure_master_list(self, scope: Scope, owner_id: str) -> str: ...

    async def ensure_personal_list(self, scope: Scope, user_id: str, name: str | None) -> str: ...

    async def ensure_family_list(self, scope: Scope) -> str: ...

    async def insert(self, scope: Scope, task: NewTask) -> str: ...

    async def update(self, scope: Scope, task_id: str, changes: Mapping[str, Any]) -> None: ...

    async def mirror_color(
        self, scope: Scope, source_id: str, color: str | None, now: datetime
    ) -> None:
        """Set ``color`` on live rows whose ``source_task_id`` is ``source_id``.

        Those are the master's assignment copies only: a series' next instance
        is linked by ``series_id``, never by ``source_task_id``.
        """
        ...

    async def sync_tags(self, scope: Scope, task_id: str, names: Sequence[str]) -> None:
        """Make the task's tags exactly ``names`` (already clean), creating missing tags."""
        ...

    async def ensure_tags(self, scope: Scope, names: Sequence[str]) -> dict[str, str]:
        """name -> tag id, creating missing tags with the default colour."""
        ...

    async def link_tags(self, task_id: str, tag_ids: Sequence[str]) -> None: ...

    async def copy_tags(self, from_task_id: str, to_task_id: str) -> None: ...

    async def add_occurrence(self, scope: Scope, occ: Occurrence) -> None:
        """Record a finished instance, replacing any earlier record for the same task."""
        ...

    async def latest_in_series(self, scope: Scope, series_id: str) -> TaskRecord | None:
        """The series' newest live instance (by ``created_at``, then id)."""
        ...

    async def views(self, scope: Scope, task_ids: Sequence[str]) -> list[TaskView]:
        """Screen views for these ids, in the given order."""
        ...

    async def list_master(self, scope: Scope, list_id: str, f: TaskFilters) -> list[TaskView]:
        """Filtered and ordered (score sort: newest first; the service re-sorts)."""
        ...

    async def categories(self, scope: Scope, list_id: str) -> list[str]: ...

    async def unfiled(self, scope: Scope, list_id: str) -> list[UnfiledTask]: ...

    async def open_in_list(self, scope: Scope, list_id: str) -> list[TaskView]: ...

    async def open_assigned_to(self, scope: Scope, user_id: str) -> list[TaskView]:
        """Open tasks assigned to the person or to a team they're on."""
        ...

    async def all_tags(self, scope: Scope) -> list[Tag]: ...

    async def series_heads(self, scope: Scope) -> list[SeriesHead]: ...

    async def occurrences(self, scope: Scope, series_ids: Sequence[str]) -> list[OccurrenceRow]:
        """Ordered by due date, then when logged."""
        ...

    async def owned_workdays(
        self, scope: Scope, owner_id: str, start: date, end: date
    ) -> list[DatedItem]: ...

    async def invited_workdays(
        self, scope: Scope, user_id: str, start: date, end: date
    ) -> list[DatedItem]: ...

    async def dated_in_list(
        self, scope: Scope, list_id: str, start: date, end: date
    ) -> list[DatedItem]: ...

    async def dated_assigned_to(
        self, scope: Scope, user_id: str, start: date, end: date
    ) -> list[DatedItem]: ...


# ---------------------------------------------------------------- validation


def _fail(
    message: str, *, key: str, params: Mapping[str, object] | None = None
) -> ValidationFailed:
    return ValidationFailed(message, key=key, params=params)


def parse_date(value: Any) -> date | None:
    """``YYYY-MM-DD`` or None; anything else is the form's "Date must be YYYY-MM-DD"."""
    if value is None:
        return None
    if isinstance(value, date):
        return value
    if not isinstance(value, str) or not _DATE_RE.match(value):
        raise _fail("Date must be YYYY-MM-DD", key="stax.error.date_format")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise _fail("Date must be YYYY-MM-DD", key="stax.error.date_format") from exc


def _choice(value: Any, allowed: Sequence[str], label: str) -> str:
    if value not in allowed:
        raise _fail(f"Invalid {label}", key="stax.error.field_invalid", params={"field": label})
    return value


def _text(value: Any, *, max_len: int, label: str, trim: bool = False) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise _fail(f"Invalid {label}", key="stax.error.field_invalid", params={"field": label})
    out = value.strip() if trim else value
    if len(out) > max_len:
        raise _fail(
            f"{label.capitalize()} is too long (max {max_len} characters)",
            key="stax.error.field_too_long",
            params={"field": label.capitalize(), "max": max_len},
        )
    return out


def clean_tag_names(names: Sequence[str]) -> list[str]:
    """Trimmed, lowercased, de-duplicated (the quick-add convention)."""
    return list(dict.fromkeys(n.strip().lower() for n in names if n.strip()))


def _tags(value: Any) -> list[str]:
    if not isinstance(value, list) or len(value) > 25:
        raise _fail("A task can have at most 25 tags", key="stax.error.tags_too_many")
    out = []
    for raw in value:
        if not isinstance(raw, str) or not raw.strip():
            raise _fail("Tags can't be empty", key="stax.error.tag_empty")
        if len(raw.strip()) > 50:
            raise _fail("Tags are at most 50 characters", key="stax.error.tag_too_long")
        out.append(raw.strip())
    return out


def clean_task_form(data: Mapping[str, Any], *, partial: bool) -> dict[str, Any]:
    """The old ``taskFormSchema`` (snake_case keys). Only keys present in ``data`` come back.

    A null for a field that can't be cleared (title, priority, urgent, ...) is
    treated as absent, so a screen that sends ``null`` doesn't wipe it.
    """
    out: dict[str, Any] = {}
    if "title" in data and data["title"] is not None or not partial:
        title = _text(data.get("title"), max_len=500, label="title", trim=True)
        if not title:
            raise _fail("Title is required", key="stax.error.title_required")
        out["title"] = title
    if "notes" in data:
        out["notes"] = _text(data["notes"], max_len=10_000, label="notes")
    if data.get("kind") is not None:
        out["kind"] = _choice(data["kind"], TASK_KINDS, "kind")
    if "category" in data:
        out["category"] = _text(data["category"], max_len=100, label="category", trim=True)
    if "color" in data:
        out["color"] = (
            None if data["color"] is None else _choice(data["color"], TASK_COLORS, "color")
        )
    if data.get("priority") is not None:
        out["priority"] = _choice(data["priority"], PRIORITIES, "priority")
    if "value_cents" in data:
        v = data["value_cents"]
        if v is not None and (
            isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 100_000_000
        ):
            raise _fail("Value must be between $0 and $1,000,000", key="stax.error.value_range")
        out["value_cents"] = v
    if "due_date" in data:
        out["due_date"] = parse_date(data["due_date"])
    if "recurrence_rule" in data:
        r = data["recurrence_rule"]
        out["recurrence_rule"] = None if r is None else _choice(r, RECURRENCE_RULES, "repeat")
    if "days_of_week" in data:
        days = data["days_of_week"]
        if days is not None and (
            not isinstance(days, list)
            or len(days) > 7
            or any(isinstance(d, bool) or not isinstance(d, int) or not 0 <= d <= 6 for d in days)
        ):
            raise _fail(
                "Days of the week must be 0 (Sunday) to 6 (Saturday)",
                key="stax.error.weekdays_invalid",
            )
        out["days_of_week"] = days
    if data.get("urgent") is not None:
        out["urgent"] = bool(data["urgent"])
    if data.get("prioritization_model") is not None:
        out["prioritization_model"] = _choice(
            data["prioritization_model"], PRIORITIZATION_MODELS, "prioritization model"
        )
    if "delay_consequence" in data:
        text = _text(data["delay_consequence"], max_len=5_000, label="delay consequence")
        out["delay_consequence"] = (text or "").strip() or None
    if data.get("photo_required") is not None:
        out["photo_required"] = bool(data["photo_required"])
    if data.get("tags") is not None:
        out["tags"] = _tags(data["tags"])
    return out


def clean_import_rows(rows: Sequence[Mapping[str, Any]]) -> list[ImportRow]:
    """The old ``importRowsSchema``: 1 to 100 rows, each a quick-add draft plus a kind."""
    if len(rows) == 0:
        raise _fail("Nothing to import", key="stax.error.import_empty")
    if len(rows) > IMPORT_MAX:
        raise _fail("Imports are capped at 100 tasks at a time", key="stax.error.import_too_many")
    out = []
    for r in rows:
        title = _text(r.get("title"), max_len=300, label="title", trim=True)
        if not title:
            raise _fail("Every row needs a title", key="stax.error.import_row_title_required")
        value = r.get("value_cents")
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, int) or value < 0
        ):
            raise _fail("Value must be zero or more", key="stax.error.value_not_negative")
        recurrence = r.get("recurrence")
        out.append(
            ImportRow(
                title=title,
                category=_text(r.get("category"), max_len=100, label="category", trim=True),
                priority=_choice(r.get("priority"), PRIORITIES, "priority"),
                value_cents=value,
                tags=_tags(r.get("tags") if r.get("tags") is not None else []),
                due_date=parse_date(r.get("due_date")),
                recurrence=None
                if recurrence is None
                else _choice(recurrence, RECURRENCE_RULES, "repeat"),
                kind=_choice(r.get("kind"), TASK_KINDS, "kind"),
            )
        )
    return out


_LIST_PREFIX = re.compile(r"^(?:[-*•]+|\d+[.)])\s+")
_CHECKBOX = re.compile(r"^\[[ xX]?\]\s*")


def strip_list_prefix(line: str) -> str:
    """Drop "-", "*", "•", "1.", "2)", "[ ]" / "[x]" so a pasted list imports cleanly."""
    s = _LIST_PREFIX.sub("", line.strip())
    return _CHECKBOX.sub("", s).strip()


def preview_import(text: str, today: date) -> list[QuickAdd]:
    """One draft per non-empty pasted line, parsed with the quick-add tokens."""
    out = []
    for raw in re.split(r"\r?\n", text):
        line = strip_list_prefix(raw)
        if not line:
            continue
        parsed = parse_quick_add(line, today)
        if parsed.title:
            out.append(parsed)
    return out


# ---------------------------------------------------------------- pure read rules


def build_patterns(
    heads: Sequence[SeriesHead],
    occurrences: Sequence[OccurrenceRow],
    *,
    strip: int = 10,
    min_occurrences: int = 2,
) -> list[PatternSeries]:
    """The last ``strip`` occurrences per series, and how many were on time.

    Recency, not a lifetime tally: a running "late N times" only grows and
    never shows whether things are improving. Series with fewer than
    ``min_occurrences`` logged aren't worth a pattern yet.
    """
    current: dict[str, SeriesHead] = {}
    for h in heads:
        seen = current.get(h.series_id)
        if seen is None or h.created_at > seen.created_at:
            current[h.series_id] = h
    by_series: dict[str, list[OccurrenceRow]] = {}
    for o in occurrences:
        by_series.setdefault(o.series_id, []).append(o)
    out = []
    for series_id, head in current.items():
        all_occ = by_series.get(series_id, [])
        if len(all_occ) < min_occurrences:
            continue
        last = all_occ[-strip:]
        out.append(
            PatternSeries(
                series_id=series_id,
                title=head.title,
                assignee_name=head.assignee_name,
                occurrences=last,
                on_time_count=sum(1 for o in last if not o.was_late),
                total=len(last),
            )
        )
    return sorted(out, key=lambda s: (s.title.casefold(), s.title))


def month_grid(month: date) -> tuple[date, date]:
    """First and last day of the Sunday-first weeks that cover ``month``."""
    first = month.replace(day=1)
    last = month.replace(day=monthrange(month.year, month.month)[1])
    # date.weekday(): Monday=0 .. Sunday=6; Sunday-first weeks.
    start = first - timedelta(days=(first.weekday() + 1) % 7)
    end = last + timedelta(days=(5 - last.weekday()) % 7)
    return start, end


def parse_month(value: str | None, today: date) -> date:
    """``YYYY-MM`` -> the 1st of that month; anything else -> this month (household time)."""
    if value and re.fullmatch(r"\d{4}-\d{2}", value):
        year, month = int(value[:4]), int(value[5:])
        if 1 <= month <= 12 and year >= 1:
            return date(year, month, 1)
    return today.replace(day=1)


# ---------------------------------------------------------------- service


FINISHED_STATUSES = ("done", "verified", "paid")


class TaskService:
    def __init__(
        self,
        repo: TaskRepository,
        clock: Clock,
        audit: AuditLog,
        assigner: SeriesAssigner | None = None,
    ) -> None:
        self.repo = repo
        self.clock = clock
        self.audit = audit
        self.assigner = assigner

    # ---- guards

    @staticmethod
    def _admin(user: Principal) -> None:
        if not user.is_admin:
            raise AdminRequired(ADMIN_ONLY, key="stax.error.admin_only")

    async def _owned(self, scope: Scope, user: Principal, task_id: str) -> TaskRecord:
        """A live task the admin created or that sits on a list they own (else 404)."""
        task = await self.repo.find(scope, task_id)
        if task is None:
            raise NotFound(NOT_FOUND, key="stax.error.task_not_found")
        if task.created_by == user.id or await self.repo.owns_list(scope, user.id, task.list_id):
            return task
        raise NotFound(NOT_FOUND, key="stax.error.task_not_found")

    # ---- create

    async def quick_add(self, scope: Scope, user: Principal, text: str) -> str:
        """``Mow lawn @yard !p1 $20 #weekend due:sat every:week`` onto the master list."""
        self._admin(user)
        parsed = parse_quick_add(text or "", self.clock.today())
        if not parsed.title:
            raise _fail("Task needs a title", key="stax.error.task_title_needed")
        list_id = await self.repo.ensure_master_list(scope, user.id)
        task_id = await self.repo.insert(
            scope,
            NewTask(
                list_id=list_id,
                title=parsed.title,
                created_by=user.id,
                category=parsed.category,
                priority=parsed.priority,
                value_cents=parsed.value_cents,
                due_date=parsed.due_date,
                recurrence_rule=parsed.recurrence,
            ),
        )
        if parsed.tags:
            await self.repo.sync_tags(scope, task_id, clean_tag_names(parsed.tags))
        await self.audit.record(
            scope, "task.created", "task", task_id, {"via": "quickadd", "title": parsed.title}
        )
        return task_id

    async def create(self, scope: Scope, user: Principal, data: Mapping[str, Any]) -> str:
        self._admin(user)
        d = clean_task_form(data, partial=False)
        model = d.get("prioritization_model", "eisenhower")
        delay = d.get("delay_consequence")
        if requires_delay_consequence(model, d.get("urgent", False)) and not delay:
            raise _fail(DELAY_CONSEQUENCE_ERROR, key=DELAY_CONSEQUENCE_ERROR_KEY)
        list_id = await self.repo.ensure_master_list(scope, user.id)
        # A recurring task is its own series id from the start; every spawn copies it.
        task_id = str(uuid.uuid4())
        await self.repo.insert(
            scope,
            NewTask(
                id=task_id,
                list_id=list_id,
                title=d["title"],
                created_by=user.id,
                notes=d.get("notes"),
                kind=d.get("kind", "work"),
                category=d.get("category"),
                color=d.get("color"),
                priority=d.get("priority", "p2"),
                value_cents=d.get("value_cents"),
                due_date=d.get("due_date"),
                recurrence_rule=d.get("recurrence_rule"),
                days_of_week=d.get("days_of_week"),
                urgent=d.get("urgent", False),
                prioritization_model=model,
                delay_consequence=delay,
                photo_required=d.get("photo_required", False),
                series_id=task_id if d.get("recurrence_rule") else None,
            ),
        )
        if d.get("tags"):
            await self.repo.sync_tags(scope, task_id, clean_tag_names(d["tags"]))
        await self.audit.record(scope, "task.created", "task", task_id, {"title": d["title"]})
        return task_id

    # ---- update / delete

    async def update(
        self, scope: Scope, user: Principal, task_id: str, data: Mapping[str, Any]
    ) -> None:
        """Change only the fields sent; an explicit null clears a clearable field."""
        self._admin(user)
        d = clean_task_form(data, partial=True)
        task = await self._owned(scope, user, task_id)

        # Gate on the resulting state: urgent, the model and the written cost of
        # delay can each change on their own, so check them together.
        model = d.get("prioritization_model", task.prioritization_model)
        urgent = d.get("urgent", task.urgent)
        delay = d.get("delay_consequence", task.delay_consequence)
        if requires_delay_consequence(model, urgent) and not delay:
            raise _fail(DELAY_CONSEQUENCE_ERROR, key=DELAY_CONSEQUENCE_ERROR_KEY)

        tags = d.pop("tags", None)
        changes: dict[str, Any] = dict(d)
        changed = [_CAMEL.get(k, k) for k in d]
        # A task that only now becomes recurring starts its series here.
        if d.get("recurrence_rule") and not task.series_id:
            changes["series_id"] = task.id
            changed.append("seriesId")
        changes["updated_at"] = self.clock.now()
        await self.repo.update(scope, task.id, changes)
        if tags is not None:
            await self.repo.sync_tags(scope, task.id, clean_tag_names(tags))
            changed.append("tags")
        await self.audit.record(scope, "task.updated", "task", task.id, {"changed": changed})

    async def delete(self, scope: Scope, user: Principal, task_id: str) -> None:
        """Soft delete: the row stays for history (payments, occurrences) but drops from views."""
        self._admin(user)
        task = await self._owned(scope, user, task_id)
        now = self.clock.now()
        await self.repo.update(scope, task.id, {"deleted_at": now, "updated_at": now})
        await self.audit.record(scope, "task.deleted", "task", task.id, {"title": task.title})

    # ---- status

    async def set_status(self, scope: Scope, user: Principal, task_id: str, status: str) -> None:
        """Move a task. Finishing the newest instance of a series spawns the next one.

        Moving back out of done/verified clears the completion stamps, so the
        task reads as open again and finishing it later counts as a finish.
        """
        self._admin(user)
        if status not in TASK_STATUSES:
            raise _fail("Invalid status", key="stax.error.status_invalid")
        task = await self._owned(scope, user, task_id)

        now = self.clock.now()
        changes: dict[str, Any] = {"status": status, "updated_at": now}
        if status in ("done", "verified"):
            if task.completed_at is None:
                changes["completed_at"] = now
                changes["completed_by_user_id"] = user.id
            if status == "verified" and task.verified_at is None:
                changes["verified_at"] = now
            if status == "done" and task.verified_at is not None:
                changes["verified_at"] = None
        elif status != "paid":
            # Reopened: no longer finished.
            changes["completed_at"] = None
            changes["completed_by_user_id"] = None
            changes["verified_at"] = None
        await self.repo.update(scope, task.id, changes)

        spawned_id: str | None = None
        if status in ("done", "verified"):
            spawned_id = await self.continue_series(scope, task.id, completed_by=user.id)

        meta: dict[str, Any] = {"from": task.status, "to": status}
        if spawned_id:
            meta["spawnedTaskId"] = spawned_id
        await self.audit.record(scope, "task.status_changed", "task", task.id, meta)

    async def continue_series(
        self, scope: Scope, task_id: str, *, completed_by: str | None
    ) -> str | None:
        """If this finished task is its series' newest instance, start the next one.

        Safe to call more than once and from any path that finishes a task (the
        admin's status change, a worker finishing the job, a payment): it
        records the finish once per task and spawns only from the newest live
        instance, so reopening and re-finishing an older one never doubles the
        series. Returns the new instance's id, or None.
        """
        task = await self.repo.find(scope, task_id)
        if task is None or task.status not in FINISHED_STATUSES:
            return None
        rule = as_recurrence(task.recurrence_rule)
        if rule is None:
            return None
        # The series id is stable; old series that predate it start one here.
        series_id = task.series_id or task.id
        if task.series_id is None:
            await self.repo.update(scope, task.id, {"series_id": series_id})
        finished_at = task.completed_at or self.clock.now()
        today = self.clock.today()
        if task.due_date is not None:
            # Late = finished after the due day ended, in the household's time zone.
            finished_on = self.clock.local_date(finished_at)
            await self.repo.add_occurrence(
                scope,
                Occurrence(
                    series_id=series_id,
                    task_id=task.id,
                    due_date=task.due_date,
                    completed_at=finished_at,
                    was_late=finished_on > task.due_date,
                    completed_by_user_id=completed_by,
                ),
            )
        latest = await self.repo.latest_in_series(scope, series_id)
        if latest is not None and latest.id != task.id:
            return None
        return await self._spawn_next(scope, task, rule, series_id, today)

    async def _spawn_next(
        self, scope: Scope, task: TaskRecord, rule: str, series_id: str, today: date
    ) -> str:
        """The series' next instance: the same task, due one period on, assigned as before."""
        spawned = await self.repo.insert(
            scope,
            NewTask(
                list_id=task.list_id,
                title=task.title,
                created_by=task.created_by,
                notes=task.notes,
                kind=task.kind,
                category=task.category,
                color=task.color,
                priority=task.priority,
                value_cents=task.value_cents,
                photo_required=task.photo_required,
                recurrence_rule=rule,
                days_of_week=task.days_of_week,
                urgent=task.urgent,
                prioritization_model=task.prioritization_model,
                delay_consequence=task.delay_consequence,
                project_id=task.project_id,
                series_id=series_id,
                due_date=next_due_date(rule, task.due_date, today),  # type: ignore[arg-type]
            ),
        )
        await self.repo.copy_tags(task.id, spawned)
        await self.audit.record(
            scope, "task.created", "task", spawned, {"via": "recurrence", "sourceTaskId": task.id}
        )
        if self.assigner is not None and (task.assigned_to_user_id or task.assigned_team_id):
            await self.assigner.assign_series_instance(
                scope,
                task_id=spawned,
                user_id=task.assigned_to_user_id,
                team_id=None if task.assigned_to_user_id else task.assigned_team_id,
                assigned_by=task.created_by,
            )
        return spawned

    async def bulk_set_status(
        self, scope: Scope, user: Principal, ids: Sequence[str], status: str
    ) -> tuple[int, int]:
        """One status for many tasks, one at a time so recurrence behaves as for one.

        Returns ``(updated, failed)``; a task that isn't found (or isn't the
        admin's) counts as failed rather than stopping the batch.
        """
        self._admin(user)
        if not ids:
            raise _fail("Nothing selected", key="stax.error.nothing_selected")
        if len(ids) > BULK_MAX:
            raise _fail("Too many at once (max 500)", key="stax.error.too_many_at_once")
        if status not in TASK_STATUSES:
            raise _fail("Invalid status", key="stax.error.status_invalid")
        updated = failed = 0
        for task_id in dict.fromkeys(ids):
            try:
                await self.set_status(scope, user, task_id, status)
            except StaxError:
                failed += 1
            else:
                updated += 1
        return updated, failed

    # ---- labels

    async def set_color(
        self, scope: Scope, user: Principal, task_id: str, color: str | None
    ) -> None:
        """Colour label (None clears), mirrored onto live linked copies so /jobs matches."""
        self._admin(user)
        if color is not None and color not in TASK_COLORS:
            raise _fail("Invalid color", key="stax.error.color_invalid")
        task = await self._owned(scope, user, task_id)
        now = self.clock.now()
        await self.repo.update(scope, task.id, {"color": color, "updated_at": now})
        await self.repo.mirror_color(scope, task.id, color, now)
        await self.audit.record(scope, "task.color_set", "task", task.id, {"color": color})

    async def quiet(self, scope: Scope, user: Principal, task_id: str) -> None:
        """ "Quiet for today": hides the loud late styling for today only; not a completion."""
        self._admin(user)
        task = await self._owned(scope, user, task_id)
        await self.repo.update(
            scope, task.id, {"quieted_on": self.clock.today(), "updated_at": self.clock.now()}
        )

    # ---- import

    def preview_import(self, user: Principal, text: str) -> list[QuickAdd]:
        self._admin(user)
        return preview_import(text or "", self.clock.today())

    async def import_rows(
        self, scope: Scope, user: Principal, rows: Sequence[Mapping[str, Any]]
    ) -> int:
        """Bulk create from a previewed paste. Chores go to the Family list, the rest to master."""
        self._admin(user)
        clean = clean_import_rows(rows)
        master = await self.repo.ensure_master_list(scope, user.id)
        family = (
            await self.repo.ensure_family_list(scope)
            if any(r.kind == "chore" for r in clean)
            else None
        )
        tag_ids = await self.repo.ensure_tags(
            scope, clean_tag_names([t for r in clean for t in r.tags])
        )
        for r in clean:
            task_id = await self.repo.insert(
                scope,
                NewTask(
                    list_id=family if r.kind == "chore" and family else master,
                    title=r.title,
                    created_by=user.id,
                    kind=r.kind,
                    category=r.category,
                    priority=r.priority,
                    value_cents=r.value_cents,
                    due_date=r.due_date,
                    recurrence_rule=r.recurrence,
                ),
            )
            wanted = [tag_ids[n] for n in clean_tag_names(r.tags) if n in tag_ids]
            if wanted:
                await self.repo.link_tags(task_id, wanted)
        await self.audit.record(scope, "tasks.imported", "task", None, {"count": len(clean)})
        return len(clean)

    # ---- lists

    async def ensure_master_list(self, scope: Scope, user: Principal) -> str:
        self._admin(user)
        return await self.repo.ensure_master_list(scope, user.id)

    async def ensure_personal_list(
        self, scope: Scope, user: Principal, for_user_id: str | None, name: str | None
    ) -> str:
        """Your own list, or (admins) someone else's, e.g. before assigning them work."""
        target = for_user_id or user.id
        if target != user.id:
            self._admin(user)
        return await self.repo.ensure_personal_list(scope, target, name)

    # ---- reads

    async def list_master(
        self, scope: Scope, user: Principal, filters: TaskFilters
    ) -> list[TaskView]:
        if not user.is_admin:
            raise AdminRequired(
                "Only an admin can read the master list", key="stax.error.admin_only_master_list"
            )
        list_id = await self.repo.master_list_id(scope, user.id)
        if list_id is None:
            return []
        views = await self.repo.list_master(scope, list_id, filters)
        if filters.sort not in ("due", "value", "created"):
            views.sort(key=lambda v: v.score, reverse=True)  # stable: newest first on ties
        return views

    async def get(self, scope: Scope, user: Principal, task_id: str) -> TaskView:
        """Admins: a task they own. Everyone else: a task assigned straight to them."""
        task = await self.repo.find(scope, task_id)
        if task is None:
            raise NotFound(NOT_FOUND, key="stax.error.task_not_found")
        if user.is_admin:
            allowed = task.created_by == user.id or await self.repo.owns_list(
                scope, user.id, task.list_id
            )
        else:
            allowed = task.assigned_to_user_id == user.id
        if not allowed:
            raise NotFound(NOT_FOUND, key="stax.error.task_not_found")
        return (await self.repo.views(scope, [task.id]))[0]

    async def categories(self, scope: Scope, user: Principal) -> list[str]:
        if not user.is_admin:
            return []
        list_id = await self.repo.master_list_id(scope, user.id)
        return await self.repo.categories(scope, list_id) if list_id else []

    async def unfiled(self, scope: Scope, user: Principal) -> list[UnfiledTask]:
        """Master-list tasks not yet in a project (the "add to project" picker)."""
        if not user.is_admin:
            return []
        list_id = await self.repo.master_list_id(scope, user.id)
        return await self.repo.unfiled(scope, list_id) if list_id else []

    async def prioritization(self, scope: Scope, user: Principal) -> list[TaskView]:
        """Everyone's own open tasks for /matrix (deliberately not admin-only).

        Admins see their master list; everyone else what is assigned to them
        or one of their teams.
        """
        if user.is_admin:
            list_id = await self.repo.master_list_id(scope, user.id)
            return await self.repo.open_in_list(scope, list_id) if list_id else []
        return await self.repo.open_assigned_to(scope, user.id)

    async def matrix(self, scope: Scope, user: Principal, model: str) -> MatrixView:
        """Open tasks of one prioritization model, grouped by their computed quadrant."""
        model = model if model in PRIORITIZATION_MODELS else "eisenhower"
        out = MatrixView(model=model, quadrants={q: [] for q in QUADRANTS})
        for v in await self.prioritization(scope, user):
            if v.prioritization_model == model and v.quadrant is not None:
                out.quadrants[v.quadrant].append(v)
        return out

    async def tags(self, scope: Scope) -> list[Tag]:
        return await self.repo.all_tags(scope)

    async def patterns(self, scope: Scope, user: Principal) -> list[PatternSeries]:
        """Parents only: it lays every member's lateness side by side, and kids shouldn't
        compare themselves on it."""
        self._admin(user)
        heads = await self.repo.series_heads(scope)
        if not heads:
            return []
        occ = await self.repo.occurrences(scope, list({h.series_id for h in heads}))
        return build_patterns(heads, occ)

    async def calendar(
        self, scope: Scope, user: Principal, start: date, end: date
    ) -> list[CalEvent]:
        """Dated work days and tasks between ``start`` and ``end`` (inclusive), by role.

        Admins: work days they own and dated master-list tasks. Everyone else:
        work days they're invited to and dated tasks assigned to them or their teams.
        """
        if end < start:
            raise _fail(
                "The end date is before the start date", key="stax.error.date_range_backwards"
            )
        if (end - start).days > 400:
            raise _fail("Pick a range of at most a year", key="stax.error.date_range_too_long")
        events: list[CalEvent] = []
        if user.is_admin:
            days = await self.repo.owned_workdays(scope, user.id, start, end)
            list_id = await self.repo.master_list_id(scope, user.id)
            tasks = await self.repo.dated_in_list(scope, list_id, start, end) if list_id else []
            task_href = "/tasks/"
        else:
            days = await self.repo.invited_workdays(scope, user.id, start, end)
            tasks = await self.repo.dated_assigned_to(scope, user.id, start, end)
            task_href = "/jobs/"
        for w in days:
            events.append(CalEvent(w.date, "workday", w.id, w.title, f"/projects/{w.id}", None))
        for t in tasks:
            events.append(CalEvent(t.date, "task", t.id, t.title, task_href + t.id, t.value_cents))
        return events


_CAMEL = {
    "value_cents": "valueCents",
    "due_date": "dueDate",
    "recurrence_rule": "recurrenceRule",
    "days_of_week": "daysOfWeek",
    "prioritization_model": "prioritizationModel",
    "delay_consequence": "delayConsequence",
    "photo_required": "photoRequired",
}

__all__ = [
    "CalEvent",
    "ImportRow",
    "MatrixView",
    "NewTask",
    "PatternSeries",
    "TaskFilters",
    "TaskRecord",
    "TaskRepository",
    "TaskService",
    "clean_import_rows",
    "clean_task_form",
    "month_grid",
    "parse_month",
    "preview_import",
]
