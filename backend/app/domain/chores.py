"""Chores and allowance: the Family circle's own board.

Ported from ``lib/family.ts`` and ``chores/actions.ts``. The Family circle is
the built-in team flagged ``is_family`` (admins always count as family).
Chores are kind "chore" tasks on its list. Any family member may add, complete,
quiet and flag chores; only an admin deletes them. A completed chore's value
accrues to whoever completed it (the allowance). Completing a recurring chore
spawns the next one, due per ``rules.next_due_date``, and logs the occurrence.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Final, Protocol

from .clock import Clock
from .crew import NewTask, TaskRecord, aware
from .errors import AdminRequired, Conflict, Forbidden, NotFound, ValidationFailed
from .models import Principal, Scope
from .ports import AuditLog, Notifier
from .rules import as_recurrence, format_cents, next_due_date, parse_quick_add
from .task_view import TaskView

UNDO_WINDOW: Final = timedelta(minutes=10)
DONE_WINDOW: Final = timedelta(days=7)
ALLOWANCE_WINDOW: Final = timedelta(days=30)
MAX_CHORE_INPUT: Final = 1000
FAMILY_ONLY: Final = "Family only"


@dataclass(frozen=True)
class FamilyMember:
    id: str
    name: str | None


@dataclass(frozen=True)
class FamilyCircle:
    team_id: str
    list_id: str


@dataclass(frozen=True)
class ChoreView:
    task: TaskView
    completed_by_user_id: str | None
    completed_by_name: str | None


@dataclass(frozen=True)
class AllowanceTally:
    user_id: str
    name: str | None
    total_cents: int
    last30_cents: int


@dataclass(frozen=True)
class EarnedChore:
    completed_by_user_id: str
    value_cents: int
    completed_at: datetime | None


@dataclass(frozen=True)
class Occurrence:
    series_id: str
    task_id: str
    due_date: date
    completed_at: datetime
    was_late: bool
    completed_by_user_id: str


class ChoreRepository(Protocol):
    async def ensure_family(self, scope: Scope) -> FamilyCircle:
        """The Family team and its list, made on first use."""
        ...

    async def is_family_member(self, scope: Scope, user: Principal) -> bool: ...

    async def person(self, user_id: str) -> Principal | None: ...

    async def family_members(self, scope: Scope) -> list[FamilyMember]:
        """Active admins first, then the Family team by name; each person once."""
        ...

    async def admin_ids(self) -> list[str]: ...

    async def names(self, user_ids: Sequence[str]) -> dict[str, str | None]: ...

    async def get_chore(self, scope: Scope, list_id: str, task_id: str) -> TaskRecord | None:
        """A non-deleted kind "chore" task on that list."""
        ...

    async def chore_views(
        self, scope: Scope, list_id: str, done_since: datetime
    ) -> list[ChoreView]:
        """Open chores, plus done/verified ones completed since ``done_since``."""
        ...

    async def earned(self, scope: Scope, list_id: str) -> list[EarnedChore]:
        """Non-deleted chores with a completer and a value."""
        ...

    async def insert_task(self, scope: Scope, task: NewTask) -> str: ...

    async def update_task(self, scope: Scope, task_id: str, **values: Any) -> None: ...

    async def add_tags(self, scope: Scope, task_id: str, names: Sequence[str]) -> None:
        """Find or create tags by (lowercased) name and link them."""
        ...

    async def copy_tags(self, scope: Scope, from_task_id: str, to_task_id: str) -> None: ...

    async def add_occurrence(self, scope: Scope, occurrence: Occurrence) -> None: ...


def order_chores(chores: Sequence[ChoreView]) -> list[ChoreView]:
    """Open first by due date (none last, oldest created first among those), then
    done ones newest first."""
    open_ = [c for c in chores if c.task.completed_at is None]
    done = [c for c in chores if c.task.completed_at is not None]
    open_.sort(
        key=lambda c: (
            c.task.due_date is None,
            c.task.due_date or date.min,
            aware(c.task.created_at),
        )
    )
    done.sort(key=lambda c: aware(c.task.completed_at), reverse=True)  # type: ignore[arg-type,return-value]
    return open_ + done


def tally_allowance(
    members: Sequence[FamilyMember],
    earned: Sequence[EarnedChore],
    other_names: dict[str, str | None],
    now: datetime,
) -> list[AllowanceTally]:
    """Every family member gets a row, even at zero; past completers who left the
    circle keep theirs. Highest total first, then by name."""
    totals: dict[str, list[int]] = {m.id: [0, 0] for m in members}
    names: dict[str, str | None] = {m.id: m.name for m in members}
    for uid, name in other_names.items():
        totals.setdefault(uid, [0, 0])
        names.setdefault(uid, name)
    cutoff = now - ALLOWANCE_WINDOW
    for e in earned:
        bucket = totals.get(e.completed_by_user_id)
        if bucket is None:
            continue
        bucket[0] += e.value_cents
        if e.completed_at is not None and aware(e.completed_at) >= cutoff:  # type: ignore[operator]
            bucket[1] += e.value_cents
    out = [AllowanceTally(uid, names.get(uid), t[0], t[1]) for uid, t in totals.items()]
    out.sort(key=lambda t: (-t.total_cents, t.name or ""))
    return out


@dataclass
class ChoreService:
    repo: ChoreRepository
    clock: Clock
    audit: AuditLog
    notifier: Notifier

    async def _require_family(self, scope: Scope, user: Principal) -> FamilyCircle:
        if not await self.repo.is_family_member(scope, user):
            raise Forbidden(FAMILY_ONLY, key="stax.error.only_family")
        return await self.repo.ensure_family(scope)

    async def _chore(self, scope: Scope, circle: FamilyCircle, task_id: str) -> TaskRecord:
        if not task_id:
            raise ValidationFailed("Missing id", key="stax.error.missing_id")
        chore = await self.repo.get_chore(scope, circle.list_id, task_id)
        if chore is None:
            raise NotFound("Chore not found", key="stax.error.chore_not_found")
        return chore

    # ---------- the circle

    async def circle(self, scope: Scope) -> FamilyCircle:
        return await self.repo.ensure_family(scope)

    async def is_member(self, scope: Scope, user_id: str) -> bool:
        person = await self.repo.person(user_id)
        return person is not None and await self.repo.is_family_member(scope, person)

    async def members(self, scope: Scope) -> list[FamilyMember]:
        return await self.repo.family_members(scope)

    async def owner_ids(self) -> list[str]:
        return await self.repo.admin_ids()

    # ---------- reads

    async def chores(self, scope: Scope, user: Principal) -> list[ChoreView]:
        circle = await self._require_family(scope, user)
        views = await self.repo.chore_views(scope, circle.list_id, self.clock.now() - DONE_WINDOW)
        return order_chores(views)

    async def allowance(self, scope: Scope, user: Principal) -> list[AllowanceTally]:
        circle = await self._require_family(scope, user)
        members = await self.repo.family_members(scope)
        earned = await self.repo.earned(scope, circle.list_id)
        known = {m.id for m in members}
        others = list({e.completed_by_user_id for e in earned} - known)
        other_names = await self.repo.names(others) if others else {}
        return tally_allowance(members, earned, other_names, self.clock.now())

    # ---------- writes

    async def add(self, scope: Scope, user: Principal, text: str) -> str:
        circle = await self._require_family(scope, user)
        raw = (text or "").strip()
        if not raw:
            raise ValidationFailed("Chore needs a title", key="stax.error.chore_title_required")
        if len(raw) > MAX_CHORE_INPUT:
            raise ValidationFailed("That's a bit long", key="stax.error.chore_title_too_long")
        parsed = parse_quick_add(raw, self.clock.today())
        if not parsed.title:
            raise ValidationFailed("Chore needs a title", key="stax.error.chore_title_required")

        # A recurring chore is its own series: every spawn copies this id forward.
        task_id = str(uuid.uuid4())
        await self.repo.insert_task(
            scope,
            NewTask(
                id=task_id,
                list_id=circle.list_id,
                title=parsed.title,
                kind="chore",
                category=parsed.category,
                priority=parsed.priority,
                value_cents=parsed.value_cents,
                due_date=parsed.due_date,
                recurrence_rule=parsed.recurrence,
                series_id=task_id if parsed.recurrence else None,
                status="backlog",
                created_by=user.id,
                created_at=self.clock.now(),
            ),
        )
        if parsed.tags:
            await self.repo.add_tags(scope, task_id, parsed.tags)
        await self.audit.record(
            scope, "chore.added", "task", task_id, {"via": "quickadd", "title": parsed.title}
        )
        return task_id

    async def complete(self, scope: Scope, user: Principal, task_id: str) -> str | None:
        """Mark a chore done; returns the next occurrence's id for a recurring one."""
        circle = await self._require_family(scope, user)
        chore = await self._chore(scope, circle, task_id)
        if chore.completed_at is not None or chore.status in ("done", "verified", "paid"):
            raise Conflict("Already done", key="stax.error.chore_already_done")

        now, today = self.clock.now(), self.clock.today()
        await self.repo.update_task(
            scope,
            chore.id,
            status="done",
            completed_at=now,
            completed_by_user_id=user.id,
            updated_at=now,
        )

        spawned: str | None = None
        rule = as_recurrence(chore.recurrence_rule)
        if rule is not None:
            series_id = chore.series_id or chore.id
            spawned = await self.repo.insert_task(
                scope,
                NewTask(
                    list_id=chore.list_id,
                    title=chore.title,
                    notes=chore.notes,
                    kind="chore",
                    category=chore.category,
                    priority=chore.priority,
                    value_cents=chore.value_cents,
                    recurrence_rule=rule,
                    days_of_week=chore.days_of_week,
                    # Linked by series_id; source_task_id is for assignment copies.
                    series_id=series_id,
                    status="backlog",
                    due_date=next_due_date(rule, chore.due_date, today),
                    created_by=chore.created_by,
                    created_at=now,
                ),
            )
            if chore.series_id is None:
                # Series that predate the column get it now, so reads stay consistent.
                await self.repo.update_task(scope, chore.id, series_id=series_id)
            if chore.due_date is not None:
                await self.repo.add_occurrence(
                    scope,
                    Occurrence(
                        series_id=series_id,
                        task_id=chore.id,
                        due_date=chore.due_date,
                        completed_at=now,
                        was_late=today > chore.due_date,
                        completed_by_user_id=user.id,
                    ),
                )
            await self.repo.copy_tags(scope, chore.id, spawned)
            await self.audit.record(
                scope,
                "chore.added",
                "task",
                spawned,
                {"via": "recurrence", "sourceTaskId": chore.id},
            )

        meta: dict[str, Any] = {"title": chore.title, "valueCents": chore.value_cents}
        if spawned:
            meta["spawnedTaskId"] = spawned
        await self.audit.record(scope, "chore.completed", "task", chore.id, meta)

        if chore.value_cents is not None and chore.value_cents > 0:
            who = user.name or "Someone"
            for owner_id in await self.repo.admin_ids():
                if owner_id == user.id:
                    continue
                await self.notifier.notify(
                    scope,
                    owner_id,
                    title=f"🧹 {chore.title} done",
                    body=f"{who} — {format_cents(chore.value_cents)} to allowance",
                    url="/chores",
                )
        return spawned

    async def undo(self, scope: Scope, user: Principal, task_id: str) -> None:
        """Un-complete a chore: admins any time; the completer within ten minutes."""
        circle = await self._require_family(scope, user)
        chore = await self._chore(scope, circle, task_id)
        if chore.completed_at is None:
            raise Conflict("Not done yet", key="stax.error.chore_not_done")
        if chore.status == "paid":
            raise Conflict("Already paid out", key="stax.error.chore_already_paid")
        within = self.clock.now() - aware(chore.completed_at) <= UNDO_WINDOW  # type: ignore[operator]
        if not user.is_admin and not (chore.completed_by_user_id == user.id and within):
            raise Forbidden("Undo window has passed", key="stax.error.chore_undo_expired")
        # A spawned next occurrence stays: that's fine, it was due anyway.
        await self.repo.update_task(
            scope,
            chore.id,
            status="backlog",
            completed_at=None,
            completed_by_user_id=None,
            updated_at=self.clock.now(),
        )
        await self.audit.record(
            scope,
            "chore.undone",
            "task",
            chore.id,
            {"title": chore.title, "undidFor": chore.completed_by_user_id},
        )

    async def delete(self, scope: Scope, user: Principal, task_id: str) -> None:
        if not user.is_admin:
            raise AdminRequired(
                "Only an admin can delete chores", key="stax.error.admin_only_chore_delete"
            )
        circle = await self.repo.ensure_family(scope)
        chore = await self._chore(scope, circle, task_id)
        now = self.clock.now()
        await self.repo.update_task(scope, chore.id, deleted_at=now, updated_at=now)
        await self.audit.record(scope, "chore.deleted", "task", chore.id, {"title": chore.title})

    async def quiet(self, scope: Scope, user: Principal, task_id: str) -> None:
        """Hush the late styling for today only; it comes back tomorrow by itself."""
        circle = await self._require_family(scope, user)
        chore = await self._chore(scope, circle, task_id)
        await self.repo.update_task(
            scope, chore.id, quieted_on=self.clock.today(), updated_at=self.clock.now()
        )

    async def set_urgent(self, scope: Scope, user: Principal, task_id: str, urgent: bool) -> None:
        circle = await self._require_family(scope, user)
        chore = await self._chore(scope, circle, task_id)
        await self.repo.update_task(scope, chore.id, urgent=urgent, updated_at=self.clock.now())
        await self.audit.record(scope, "chore.urgent_set", "task", chore.id, {"urgent": urgent})
