"""Stax's task rules: pure functions, no I/O.

Ported from the Next.js app's lib/ (urgency.ts, recurrence.ts, matrix.ts,
quickadd.ts, task-types.ts, task-colors.ts). Every function takes "today" or
"now" as an argument, so the household's time zone is decided once, by the
Clock port, and these stay deterministic.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Literal

Priority = Literal["p1", "p2", "p3"]
PRIORITIES: tuple[Priority, ...] = ("p1", "p2", "p3")
TaskStatus = Literal["backlog", "assigned", "in_progress", "done", "verified", "paid"]
TASK_STATUSES: tuple[TaskStatus, ...] = (
    "backlog",
    "assigned",
    "in_progress",
    "done",
    "verified",
    "paid",
)
OPEN_STATUSES: tuple[TaskStatus, ...] = ("backlog", "assigned", "in_progress")
CLOSED_STATUSES: tuple[TaskStatus, ...] = ("done", "verified", "paid")
TaskKind = Literal["chore", "opportunity", "work", "project", "pool"]
TASK_KINDS: tuple[TaskKind, ...] = ("chore", "opportunity", "work", "project", "pool")
PrioritizationModel = Literal["eisenhower", "triage"]
PRIORITIZATION_MODELS: tuple[PrioritizationModel, ...] = ("eisenhower", "triage")
RecurrenceRule = Literal["daily", "weekly", "biweekly", "monthly"]
RECURRENCE_RULES: tuple[RecurrenceRule, ...] = ("daily", "weekly", "biweekly", "monthly")
TaskColor = Literal["red", "orange", "amber", "green", "teal", "blue", "purple", "pink", "gray"]
TASK_COLORS: tuple[TaskColor, ...] = (
    "red",
    "orange",
    "amber",
    "green",
    "teal",
    "blue",
    "purple",
    "pink",
    "gray",
)
UrgencyTier = Literal["on-track", "due-today", "late-1", "late-3"]
Quadrant = Literal["do-now", "schedule", "delegate", "drop"]

DELAY_CONSEQUENCE_ERROR = (
    "Explain the downstream consequences of delay before marking this urgent "
    "under the Triage Matrix."
)
# Its string in app/locales, for the request's language.
DELAY_CONSEQUENCE_ERROR_KEY = "stax.error.triage_needs_consequence"


def as_task_color(value: str | None) -> TaskColor | None:
    return value if value in TASK_COLORS else None  # type: ignore[return-value]


def as_recurrence(value: str | None) -> RecurrenceRule | None:
    return value if value in RECURRENCE_RULES else None  # type: ignore[return-value]


# ---------------------------------------------------------------- urgency


@dataclass(frozen=True)
class Urgency:
    tier: UrgencyTier
    is_quieted_today: bool
    days_late: int


def compute_urgency(
    due_date: date | None, status: str, quieted_on: date | None, today: date
) -> Urgency:
    """How late an open task is: on track, due today, 1-2 days late, 3+ days late.

    "Quiet for today" only hides the loud styling on the day it was set.
    """
    quiet = quieted_on == today
    if due_date is None or status in CLOSED_STATUSES or due_date > today:
        return Urgency("on-track", quiet, 0)
    if due_date == today:
        return Urgency("due-today", quiet, 0)
    days_late = (today - due_date).days
    return Urgency("late-1" if days_late <= 2 else "late-3", quiet, days_late)


# ---------------------------------------------------------------- matrix


def compute_quadrant(model: str, priority: str, urgent: bool, tier: UrgencyTier) -> Quadrant:
    """Eisenhower: urgent = flagged or due today/late. Triage: only the flag counts."""
    important = priority in ("p1", "p2")
    is_urgent = urgent if model == "triage" else urgent or tier != "on-track"
    if important and is_urgent:
        return "do-now"
    if important:
        return "schedule"
    if is_urgent:
        return "delegate"
    return "drop"


def requires_delay_consequence(model: str, urgent: bool) -> bool:
    """Under the Triage Matrix an urgent flag needs a written cost of delay."""
    return model == "triage" and urgent


# ---------------------------------------------------------------- recurrence


def add_months(d: date, months: int) -> date:
    """Like date-fns addMonths: clamp to the month's last day (Jan 31 + 1 -> Feb 28)."""
    month = d.month - 1 + months
    year = d.year + month // 12
    month = month % 12 + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def next_due_date(rule: RecurrenceRule, prior_due: date | None, completed_on: date) -> date:
    """The next occurrence, anchored on the prior due date so a schedule doesn't drift.

    A due date more than 60 days stale re-anchors on the completion date, so a
    long-ignored series doesn't spawn a pile of overdue copies.
    """
    base = prior_due or completed_on
    anchor = completed_on if base < completed_on - timedelta(days=60) else base
    if rule == "daily":
        return anchor + timedelta(days=1)
    if rule == "weekly":
        return anchor + timedelta(days=7)
    if rule == "biweekly":
        return anchor + timedelta(days=14)
    return add_months(anchor, 1)


# ---------------------------------------------------------------- scoring


def task_score(priority: str, due_date: date | None, created_at: datetime, now: datetime) -> int:
    """Priority weight + age (1/day, max 25) + due-date boost, for the default sort."""
    weight = {"p1": 100, "p2": 50}.get(priority, 20)
    age_days = max(0.0, (now - created_at).total_seconds() / 86400)
    boost = 0
    if due_date is not None:
        # Due "at noon" on the due date, as the original did (in UTC here).
        due_noon = datetime(due_date.year, due_date.month, due_date.day, 12, tzinfo=now.tzinfo)
        days_until = (due_noon - now).total_seconds() / 86400
        if days_until < 0:
            boost = 40
        elif days_until <= 1:
            boost = 30
        elif days_until <= 3:
            boost = 20
        elif days_until <= 7:
            boost = 10
    return round(weight + min(25.0, age_days) + boost)


# ---------------------------------------------------------------- quick add

_WEEKDAYS = {
    "mon": 0,
    "monday": 0,
    "tue": 1,
    "tues": 1,
    "tuesday": 1,
    "wed": 2,
    "wednesday": 2,
    "thu": 3,
    "thur": 3,
    "thurs": 3,
    "thursday": 3,
    "fri": 4,
    "friday": 4,
    "sat": 5,
    "saturday": 5,
    "sun": 6,
    "sunday": 6,
}
_RECUR = {
    "day": "daily",
    "daily": "daily",
    "week": "weekly",
    "weekly": "weekly",
    "2weeks": "biweekly",
    "biweekly": "biweekly",
    "fortnight": "biweekly",
    "month": "monthly",
    "monthly": "monthly",
}
_MONEY = re.compile(r"^\$(\d+(?:\.\d{1,2})?)$")
_MD = re.compile(r"^(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?$")
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass
class QuickAdd:
    title: str
    category: str | None = None
    priority: Priority = "p2"
    value_cents: int | None = None
    tags: list[str] = field(default_factory=list)
    due_date: date | None = None
    recurrence: RecurrenceRule | None = None


def _parse_due(raw: str, today: date) -> date | None:
    v = raw.lower()
    if v == "today":
        return today
    if v in ("tomorrow", "tmrw"):
        return today + timedelta(days=1)
    if v in _WEEKDAYS:
        ahead = (_WEEKDAYS[v] - today.weekday()) % 7 or 7  # strictly after today
        return today + timedelta(days=ahead)
    if _ISO.match(v):
        try:
            return date.fromisoformat(v)
        except ValueError:
            return None
    m = _MD.match(v)
    if m:
        month, day = int(m[1]), int(m[2])
        year = int(m[3]) if m[3] else today.year
        if year < 100:
            year += 2000
        if 1 <= month <= 12 and 1 <= day <= 31:
            try:
                d = date(year, month, day)
            except ValueError:
                return None
            if not m[3] and d < today - timedelta(days=1):
                d = d.replace(year=year + 1)
            return d
    return None


def parse_quick_add(text: str, today: date) -> QuickAdd:
    """``Mow lawn @yard !p1 $20 #weekend due:sat every:week`` -> a task draft.

    @category, !p1-!p3, $amount, #tag (repeatable), due:<today|tomorrow|weekday|
    YYYY-MM-DD|M/D[/YY]>, every:<day|week|2weeks|month>; the rest is the title.
    Tokens that don't parse stay in the title.
    """
    out = QuickAdd(title="")
    words: list[str] = []
    for token in text.split():
        lower = token.lower()
        if len(token) > 1 and token.startswith("@"):
            out.category = token[1:].lower()
            continue
        if re.fullmatch(r"!p[123]", lower):
            out.priority = lower[1:]  # type: ignore[assignment]
            continue
        money = _MONEY.match(token)
        if money:
            out.value_cents = round(float(money[1]) * 100)
            continue
        if len(token) > 1 and token.startswith("#"):
            tag = token[1:].lower()
            if tag not in out.tags:
                out.tags.append(tag)
            continue
        if lower.startswith("due:") and len(token) > 4:
            parsed = _parse_due(token[4:], today)
            if parsed is not None:
                out.due_date = parsed
                continue
        if lower.startswith("every:") and len(token) > 6:
            rule = _RECUR.get(token[6:].lower())
            if rule is not None:
                out.recurrence = rule  # type: ignore[assignment]
                continue
        words.append(token)
    out.title = " ".join(words)
    return out


def format_cents(cents: int | None) -> str:
    """$12 or $12.50 (US dollars, as the screens show)."""
    if cents is None:
        return ""
    if cents % 100 == 0:
        return f"${cents // 100:,}"
    return f"${cents / 100:,.2f}"
