"""Crew: handing work to people, the worker's side of a job, and paying them.

Ported from the Next.js app's ``tasks/assign-actions.ts``, ``jobs/actions.ts``
and ``lib/worker-queries.ts``. The rules:

- Assigning a master-list task makes a LINKED COPY on the assignee's list (their
  personal "My Jobs" list, or the team's list) with ``source_task_id`` pointing
  back at the master. Recurrence stays on the master; the copy never carries it.
- A worker moves their copy assigned -> in_progress -> done (and done ->
  in_progress to reopen). Each change mirrors back to the master, which never
  moves backward from done/verified/paid (those are the owner's to set).
- Marking a job done needs a proof photo when the job asks for one.
- Earnings are status based: done/verified is pending, paid is paid.

Pure: the repository, clock, audit log and notifier are ports.
"""

from __future__ import annotations

import contextlib
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from enum import Enum
from typing import Any, Final, Protocol

from .clock import Clock
from .errors import AdminRequired, Conflict, Forbidden, NotFound, StaxError, ValidationFailed
from .models import PAYMENT_METHODS, Principal, Scope
from .ports import AuditLog, Notifier
from .rules import format_cents
from .task_view import TaskView

# Statuses the master never moves backward from when a copy changes.
PROTECTED_MASTER_STATUSES: Final = ("done", "verified", "paid")
MAX_VALUE_CENTS: Final = 100_000_000
MAX_INSTRUCTIONS: Final = 10_000
MAX_JOB_NOTE: Final = 2000
MAX_PAYMENT_NOTE: Final = 500
MAX_PAYMENT_TASKS: Final = 100
RECENT_DONE: Final = timedelta(days=7)
EARNINGS_WINDOW: Final = timedelta(days=30)
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def aware(dt: datetime | None) -> datetime | None:
    """SQLite hands back naive datetimes; every stored time is UTC."""
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def plural(n: int) -> str:
    return "" if n == 1 else "s"


# ---------------------------------------------------------------- records


@dataclass(frozen=True)
class TaskRecord:
    """The task columns the crew rules read (a non-deleted row)."""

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
    photo_required: bool
    source_task_id: str | None
    series_id: str | None
    assigned_to_user_id: str | None
    assigned_team_id: str | None
    completed_at: datetime | None
    completed_by_user_id: str | None
    created_by: str
    created_at: datetime


@dataclass(frozen=True)
class NewTask:
    """Columns for a task insert; everything else takes the table default."""

    list_id: str
    title: str
    created_by: str
    created_at: datetime
    id: str | None = None
    notes: str | None = None
    kind: str = "work"
    category: str | None = None
    color: str | None = None
    priority: str = "p2"
    status: str = "backlog"
    value_cents: int | None = None
    due_date: date | None = None
    recurrence_rule: str | None = None
    days_of_week: list[int] | None = None
    photo_required: bool = False
    source_task_id: str | None = None
    series_id: str | None = None
    assigned_to_user_id: str | None = None
    assigned_team_id: str | None = None


class _Keep(Enum):
    KEEP = "keep"


# "Not given": take the master's value. Distinct from None, which clears it.
KEEP: Final = _Keep.KEEP


@dataclass(frozen=True)
class AssignRequest:
    task_id: str
    user_id: str | None = None
    team_id: str | None = None
    value_cents: int | None | _Keep = KEEP
    due_date: str | None | _Keep = KEEP
    instructions: str | None = None
    photo_required: bool | None = None


@dataclass(frozen=True)
class JobBoard:
    today: list[TaskView]
    upcoming: list[TaskView]
    done: list[TaskView]


@dataclass(frozen=True)
class EarningsBucket:
    tasks: list[TaskView]
    total_cents: int
    last30_cents: int = 0


@dataclass(frozen=True)
class Earnings:
    pending: EarningsBucket
    paid: EarningsBucket


@dataclass(frozen=True)
class PaymentRecord:
    id: str
    payer_id: str
    payer_name: str | None
    payee_id: str
    payee_name: str | None
    amount_cents: int
    method: str
    status: str
    external_note: str | None
    covers_task_ids: list[str]
    paid_at: datetime | None
    created_at: datetime


@dataclass(frozen=True)
class NewPayment:
    payer_id: str
    payee_id: str
    amount_cents: int
    method: str
    status: str
    external_note: str | None
    covers_task_ids: list[str]
    paid_at: datetime
    created_at: datetime


@dataclass(frozen=True)
class AccessFacts:
    """What decides who may see a task's media and comments."""

    assigned_to_user_id: str | None
    created_by: str
    team_list_team_id: str | None  # the team, when the task sits on a team list


# ---------------------------------------------------------------- ports


class TaskAccessRepository(Protocol):
    async def access_facts(self, scope: Scope, task_id: str) -> AccessFacts | None:
        """None for a missing or deleted task."""
        ...

    async def is_team_member(self, scope: Scope, team_id: str, user_id: str) -> bool: ...


class CrewRepository(TaskAccessRepository, Protocol):
    async def get_task(self, scope: Scope, task_id: str) -> TaskRecord | None:
        """A non-deleted task in scope."""
        ...

    async def owns_list(self, scope: Scope, list_id: str, user_id: str) -> bool: ...

    async def find_live_copy(self, scope: Scope, master_id: str) -> TaskRecord | None:
        """The master's assignment copy: not deleted, not paid, and carrying an assignee."""
        ...

    async def active_person(self, user_id: str) -> Principal | None:
        """The person, unless missing or deactivated."""
        ...

    async def team_name(self, scope: Scope, team_id: str) -> str | None: ...

    async def team_member_ids(self, scope: Scope, team_id: str) -> list[str]: ...

    async def user_team_ids(self, scope: Scope, user_id: str) -> list[str]: ...

    async def ensure_personal_list(self, scope: Scope, user_id: str) -> str: ...

    async def ensure_team_list(self, scope: Scope, team_id: str, team_name: str) -> str: ...

    async def insert_task(self, scope: Scope, task: NewTask) -> str: ...

    async def update_task(self, scope: Scope, task_id: str, **values: Any) -> None: ...

    async def copy_tags(self, scope: Scope, from_task_id: str, to_task_id: str) -> None: ...

    async def has_proof_media(self, scope: Scope, task_id: str) -> bool: ...

    async def first_admin_id(self) -> str | None:
        """The longest-standing active admin (who hears that work is ready)."""
        ...

    async def assigned_views(
        self,
        scope: Scope,
        user_id: str,
        team_ids: Sequence[str],
        statuses: Sequence[str],
        done_since: datetime | None = None,
    ) -> list[TaskView]:
        """Non-deleted tasks assigned to the person or one of their teams whose status
        is in ``statuses``, plus (when ``done_since`` is given) ones done since then.
        Master-list rows are left out: the worker's job is the copy."""
        ...

    async def task_view(self, scope: Scope, task_id: str) -> TaskView | None: ...

    async def insert_payment(self, scope: Scope, payment: NewPayment) -> str: ...

    async def payments(self, scope: Scope, payee_id: str | None) -> list[PaymentRecord]:
        """Non-deleted payments, newest first; only ``payee_id``'s when given."""
        ...


# ---------------------------------------------------------------- access


async def can_access_task(
    repo: TaskAccessRepository, scope: Scope, user: Principal, task_id: str
) -> bool:
    """Who may see a task's media and comments (the old ``canAccessTask``).

    Admins; the person it is assigned to; whoever created it; members of the team
    whose list it sits on. Missing or deleted tasks: nobody.
    """
    facts = await repo.access_facts(scope, task_id)
    if facts is None:
        return False
    if user.is_admin or facts.assigned_to_user_id == user.id or facts.created_by == user.id:
        return True
    if facts.team_list_team_id is None:
        return False
    return await repo.is_team_member(scope, facts.team_list_team_id, user.id)


def _sort_key_job(t: TaskView) -> tuple:
    """In progress first, then by due date (none last), then newest first."""
    created = aware(t.created_at) or datetime.min.replace(tzinfo=UTC)
    return (
        0 if t.status == "in_progress" else 1,
        t.due_date is None,
        t.due_date or date.min,
        -created.timestamp(),
    )


def _finished_at(t: TaskView) -> float:
    return (
        aware(t.completed_at) or aware(t.created_at) or datetime.min.replace(tzinfo=UTC)
    ).timestamp()


def _sum_cents(tasks: Sequence[TaskView]) -> int:
    return sum(t.value_cents or 0 for t in tasks)


def split_job_board(views: Sequence[TaskView], today: date) -> JobBoard:
    """Today (due today, overdue or undated), up next (due later), recently done."""
    today_list: list[TaskView] = []
    upcoming: list[TaskView] = []
    done: list[TaskView] = []
    for t in views:
        if t.status == "done":
            done.append(t)
        elif t.due_date is not None and t.due_date > today:
            upcoming.append(t)
        else:
            today_list.append(t)
    today_list.sort(key=_sort_key_job)
    upcoming.sort(key=_sort_key_job)
    done.sort(key=_finished_at, reverse=True)
    return JobBoard(today=today_list, upcoming=upcoming, done=done)


def tally_earnings(views: Sequence[TaskView], now: datetime) -> Earnings:
    ordered = sorted(views, key=_finished_at, reverse=True)
    pending = [t for t in ordered if t.status in ("done", "verified")]
    paid = [t for t in ordered if t.status == "paid"]
    cutoff = now - EARNINGS_WINDOW
    last30 = _sum_cents(
        [t for t in paid if t.completed_at is not None and aware(t.completed_at) >= cutoff]  # type: ignore[operator]
    )
    return Earnings(
        pending=EarningsBucket(pending, _sum_cents(pending)),
        paid=EarningsBucket(paid, _sum_cents(paid), last30),
    )


def _parse_due(value: str | None) -> date | None:
    if value is None:
        return None
    if not _ISO_DATE.match(value):
        raise ValidationFailed("Date must be YYYY-MM-DD", key="stax.error.date_format")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationFailed("Date must be YYYY-MM-DD", key="stax.error.date_format") from exc


# ---------------------------------------------------------------- service


@dataclass
class CrewService:
    repo: CrewRepository
    clock: Clock
    audit: AuditLog
    notifier: Notifier

    # ---------- helpers

    async def _owned_task(self, scope: Scope, user: Principal, task_id: str) -> TaskRecord:
        """A task the admin may hand out: one they created, or on a list they own."""
        task = await self.repo.get_task(scope, task_id)
        if task is None:
            raise NotFound("Task not found", key="stax.error.task_not_found")
        if task.created_by == user.id or await self.repo.owns_list(scope, task.list_id, user.id):
            return task
        raise NotFound("Task not found", key="stax.error.task_not_found")

    async def _may_work_on(self, scope: Scope, user: Principal, task: TaskRecord) -> bool:
        """The assignee, a member of the assigned team, or an admin."""
        if task.assigned_to_user_id == user.id or user.is_admin:
            return True
        if task.assigned_team_id:
            return await self.repo.is_team_member(scope, task.assigned_team_id, user.id)
        return False

    async def _my_task(self, scope: Scope, user: Principal, task_id: str) -> TaskRecord:
        task = await self.repo.get_task(scope, task_id)
        if task is None or not await self._may_work_on(scope, user, task):
            raise NotFound("Job not found", key="stax.error.job_not_found")
        return task

    # ---------- assignment

    async def assign(self, scope: Scope, actor: Principal, req: AssignRequest) -> str:
        """Hand a master task to one person or one team; returns the copy's id."""
        if not actor.is_admin:
            raise AdminRequired("Only an admin can do that", key="stax.error.admin_only")
        if not req.task_id:
            raise ValidationFailed("Missing id", key="stax.error.missing_id")
        if (1 if req.user_id else 0) + (1 if req.team_id else 0) != 1:
            raise ValidationFailed(
                "Pick exactly one person or team", key="stax.error.person_or_team_pick_one"
            )
        value_given = not isinstance(req.value_cents, _Keep) and req.value_cents is not None
        if value_given and not 0 <= req.value_cents <= MAX_VALUE_CENTS:  # type: ignore[operator]
            raise ValidationFailed("Value is out of range", key="stax.error.value_out_of_range")
        due = req.due_date if isinstance(req.due_date, _Keep) else _parse_due(req.due_date)
        if req.instructions is not None and len(req.instructions) > MAX_INSTRUCTIONS:
            raise ValidationFailed(
                "Instructions are too long", key="stax.error.instructions_too_long"
            )

        master = await self._owned_task(scope, actor, req.task_id)
        if await self.repo.find_live_copy(scope, master.id) is not None:
            raise Conflict("Already assigned — unassign first", key="stax.error.already_assigned")

        if req.user_id:
            assignee = await self.repo.active_person(req.user_id)
            if assignee is None:
                raise NotFound("Assignee not found", key="stax.error.assignee_not_found")
            dest_list = await self.repo.ensure_personal_list(scope, assignee.id)
        else:
            assert req.team_id is not None
            team_name = await self.repo.team_name(scope, req.team_id)
            if team_name is None:
                raise NotFound("Team not found", key="stax.error.team_not_found")
            dest_list = await self.repo.ensure_team_list(scope, req.team_id, team_name)

        # Instructions go on the copy only; the master's notes stay as they were.
        extra = (req.instructions or "").strip()
        notes = (f"{master.notes}\n\n{extra}" if master.notes else extra) if extra else master.notes
        value = master.value_cents if isinstance(req.value_cents, _Keep) else req.value_cents
        now = self.clock.now()
        copy_id = await self.repo.insert_task(
            scope,
            NewTask(
                list_id=dest_list,
                title=master.title,
                notes=notes,
                category=master.category,
                color=master.color,
                priority=master.priority,
                value_cents=value,
                due_date=master.due_date if isinstance(due, _Keep) else due,
                photo_required=(
                    master.photo_required if req.photo_required is None else req.photo_required
                ),
                # recurrence is deliberately not copied: it lives on the master.
                source_task_id=master.id,
                status="assigned",
                assigned_to_user_id=req.user_id,
                assigned_team_id=req.team_id,
                created_by=actor.id,
                created_at=now,
            ),
        )
        await self.repo.update_task(
            scope,
            master.id,
            status="assigned",
            assigned_to_user_id=req.user_id,
            assigned_team_id=req.team_id,
            updated_at=now,
        )
        meta: dict[str, Any] = {"assignedTaskId": copy_id}
        if req.user_id:
            meta["userId"] = req.user_id
        else:
            meta["teamId"] = req.team_id
        await self.audit.record(scope, "task.assigned", "task", master.id, meta)

        title = f"New job: {master.title}"
        body = f"Pays {format_cents(value)}" if value else "Check the details in Stax"
        url = f"/jobs/{copy_id}"
        recipients = (
            [req.user_id] if req.user_id else await self.repo.team_member_ids(scope, req.team_id)  # type: ignore[arg-type]
        )
        for uid in recipients:
            await self.notifier.notify(scope, uid, title=title, body=body, url=url)
        return copy_id

    async def assign_series_instance(
        self,
        scope: Scope,
        *,
        task_id: str,
        user_id: str | None,
        team_id: str | None,
        assigned_by: str,
    ) -> bool:
        """Give a recurring task's next instance to whoever had the last one.

        Runs as the admin who owns the series, through the same rules as a
        hand-made assignment (a notification included). If that can't happen,
        say the person has been deactivated, the instance just stays unassigned
        on the master list for the admin to hand out.
        """
        actor = await self.repo.active_person(assigned_by)
        if actor is None or not actor.is_admin:
            return False
        try:
            await self.assign(
                scope, actor, AssignRequest(task_id=task_id, user_id=user_id, team_id=team_id)
            )
        except StaxError:
            return False
        return True

    async def unassign(self, scope: Scope, actor: Principal, master_id: str) -> None:
        """Take the job back: the copy goes, the master returns to the backlog."""
        if not actor.is_admin:
            raise AdminRequired("Only an admin can do that", key="stax.error.admin_only")
        if not master_id:
            raise ValidationFailed("Missing id", key="stax.error.missing_id")
        master = await self._owned_task(scope, actor, master_id)
        now = self.clock.now()
        copy = await self.repo.find_live_copy(scope, master.id)
        if copy is not None:
            await self.repo.update_task(scope, copy.id, deleted_at=now, updated_at=now)
        await self.repo.update_task(
            scope,
            master.id,
            status="backlog",
            assigned_to_user_id=None,
            assigned_team_id=None,
            updated_at=now,
        )
        await self.audit.record(
            scope,
            "task.unassigned",
            "task",
            master.id,
            {"removedCopyId": copy.id} if copy else {},
        )

    async def split_team_task(
        self, scope: Scope, actor: Principal, master_id: str, user_ids: Sequence[str]
    ) -> int:
        """Give each chosen team member their own copy; the team task goes away.

        Members not picked simply drop the job. Returns how many got one.
        """
        if not actor.is_admin:
            raise AdminRequired("Only an admin can do that", key="stax.error.admin_only")
        if not master_id:
            raise ValidationFailed("Missing id", key="stax.error.missing_id")
        if not user_ids:
            raise ValidationFailed("Pick at least one member", key="stax.error.members_pick_one")
        master = await self._owned_task(scope, actor, master_id)
        if not master.assigned_team_id:
            raise Conflict(
                "This task isn't assigned to a team", key="stax.error.task_not_team_assigned"
            )
        members = set(await self.repo.team_member_ids(scope, master.assigned_team_id))
        selected = [uid for uid in dict.fromkeys(user_ids) if uid in members]
        if not selected:
            raise ValidationFailed(
                "Pick at least one member of this team", key="stax.error.members_pick_one_of_team"
            )

        created = 0
        for member_id in selected:
            now = self.clock.now()
            new_id = await self.repo.insert_task(
                scope,
                NewTask(
                    list_id=master.list_id,
                    title=master.title,
                    notes=master.notes,
                    kind=master.kind,
                    category=master.category,
                    color=master.color,
                    priority=master.priority,
                    value_cents=master.value_cents,
                    due_date=master.due_date,
                    photo_required=master.photo_required,
                    status="backlog",
                    created_by=actor.id,
                    created_at=now,
                ),
            )
            await self.repo.copy_tags(scope, master.id, new_id)
            try:
                await self.assign(scope, actor, AssignRequest(task_id=new_id, user_id=member_id))
                created += 1
            except StaxError:
                # Couldn't assign: drop the fresh task so nothing dangles.
                await self.repo.update_task(scope, new_id, deleted_at=self.clock.now())
        if created == 0:
            raise Conflict(
                "Could not assign to the selected members", key="stax.error.members_assign_failed"
            )

        await self.unassign(scope, actor, master.id)
        now = self.clock.now()
        await self.repo.update_task(scope, master.id, deleted_at=now, updated_at=now)
        await self.audit.record(
            scope, "task.split", "task", master.id, {"created": created, "members": selected}
        )
        return created

    async def mirror_to_master(self, scope: Scope, actor: Principal, copy_id: str) -> str | None:
        """Carry a copy's in_progress/done back to its master (never backward).

        Returns the master's id when this finished it, so the caller can carry a
        recurring series on (``TaskService.continue_series``).
        """
        if not copy_id:
            raise ValidationFailed("Missing id", key="stax.error.missing_id")
        copy = await self.repo.get_task(scope, copy_id)
        if copy is None:
            raise NotFound("Task not found", key="stax.error.task_not_found")
        if not copy.source_task_id:
            raise ValidationFailed(
                "Task is not a linked copy", key="stax.error.linked_copy_required"
            )
        if not await self._may_work_on(scope, actor, copy):
            raise Forbidden("Not your task", key="stax.error.not_your_task")
        if copy.status not in ("in_progress", "done"):
            return None
        master = await self.repo.get_task(scope, copy.source_task_id)
        if master is None:
            raise NotFound("Master task not found", key="stax.error.master_task_not_found")
        if master.status in PROTECTED_MASTER_STATUSES:
            return None
        now = self.clock.now()
        values: dict[str, Any] = {"status": copy.status, "updated_at": now}
        if copy.status == "done" and master.completed_at is None:
            values["completed_at"] = copy.completed_at or now
        await self.repo.update_task(scope, master.id, **values)
        await self.audit.record(
            scope,
            "task.status_changed",
            "task",
            master.id,
            {"from": master.status, "to": copy.status, "via": "mirror", "workerTaskId": copy.id},
        )
        return master.id if copy.status == "done" else None

    async def _mirror_quietly(self, scope: Scope, actor: Principal, copy_id: str) -> str | None:
        # A pool or chore task has no master, so a failed mirror is ignored; the
        # worker's own change still stands.
        with contextlib.suppress(StaxError):
            return await self.mirror_to_master(scope, actor, copy_id)
        return None

    # ---------- the worker's jobs

    async def my_jobs(self, scope: Scope, user: Principal) -> JobBoard:
        teams = await self.repo.user_team_ids(scope, user.id)
        views = await self.repo.assigned_views(
            scope,
            user.id,
            teams,
            ("assigned", "in_progress"),
            done_since=self.clock.now() - RECENT_DONE,
        )
        return split_job_board(views, self.clock.today())

    async def my_earnings(self, scope: Scope, user: Principal) -> Earnings:
        teams = await self.repo.user_team_ids(scope, user.id)
        views = await self.repo.assigned_views(scope, user.id, teams, ("done", "verified", "paid"))
        return tally_earnings(views, self.clock.now())

    async def my_job(self, scope: Scope, user: Principal, task_id: str) -> TaskView:
        """A job assigned to the person or one of their teams (admins are not let in
        just for being admins: this is the worker's view)."""
        task = await self.repo.get_task(scope, task_id)
        allowed = task is not None and (
            task.assigned_to_user_id == user.id
            or (
                task.assigned_team_id is not None
                and await self.repo.is_team_member(scope, task.assigned_team_id, user.id)
            )
        )
        view = await self.repo.task_view(scope, task_id) if allowed else None
        if view is None:
            raise NotFound("Job not found", key="stax.error.job_not_found")
        return view

    async def start_job(self, scope: Scope, user: Principal, task_id: str) -> None:
        if not task_id:
            raise ValidationFailed("Missing task id", key="stax.error.missing_task_id")
        task = await self._my_task(scope, user, task_id)
        if task.status != "assigned":
            raise Conflict(
                "Job can't be started from its current state", key="stax.error.job_cannot_start"
            )
        await self.repo.update_task(
            scope, task.id, status="in_progress", updated_at=self.clock.now()
        )
        await self._mirror_quietly(scope, user, task.id)
        await self.audit.record(scope, "job.started", "task", task.id)

    async def complete_job(
        self, scope: Scope, user: Principal, task_id: str, note: str | None = None
    ) -> str | None:
        """Finish the worker's job; returns the master's id when that finished it too."""
        if not task_id:
            raise ValidationFailed("Missing task id", key="stax.error.missing_task_id")
        note = (note or "").strip()
        if len(note) > MAX_JOB_NOTE:
            raise ValidationFailed(
                "Note is too long (max 2000 characters)", key="stax.error.note_too_long"
            )
        task = await self._my_task(scope, user, task_id)
        if task.status not in ("in_progress", "assigned"):
            raise Conflict(
                "Job can't be completed from its current state",
                key="stax.error.job_cannot_complete",
            )
        if task.photo_required and not await self.repo.has_proof_media(scope, task.id):
            raise Conflict("Add a proof photo first", key="stax.error.add_proof_photo")

        now = self.clock.now()
        notes = (f"{task.notes}\n\n{note}" if task.notes else note) if note else task.notes
        await self.repo.update_task(
            scope, task.id, status="done", completed_at=now, notes=notes, updated_at=now
        )
        finished_master = await self._mirror_quietly(scope, user, task.id)
        await self.audit.record(
            scope, "job.completed", "task", task.id, {"noteAdded": True} if note else {}
        )

        owner_id = await self.repo.first_admin_id()
        if owner_id:
            worker = user.name or user.email or "A worker"
            value = format_cents(task.value_cents) if task.value_cents is not None else "work"
            await self.notifier.notify(
                scope,
                owner_id,
                title=f"✓ {task.title}",
                body=f"{worker} finished — {value} pending review",
                url=f"/tasks/{task.source_task_id or task.id}",
            )
        return finished_master

    async def reopen_job(self, scope: Scope, user: Principal, task_id: str) -> None:
        if not task_id:
            raise ValidationFailed("Missing task id", key="stax.error.missing_task_id")
        task = await self._my_task(scope, user, task_id)
        if task.status != "done":
            raise Conflict(
                "Only finished jobs can be reopened", key="stax.error.job_reopen_finished_only"
            )
        await self.repo.update_task(
            scope, task.id, status="in_progress", completed_at=None, updated_at=self.clock.now()
        )
        await self._mirror_quietly(scope, user, task.id)
        await self.audit.record(scope, "job.reopened", "task", task.id)

    # ---------- payments

    async def mark_paid(
        self,
        scope: Scope,
        actor: Principal,
        *,
        payee_id: str,
        task_ids: Sequence[str],
        method: str | None = None,
        note: str | None = None,
    ) -> PaymentRecord:
        """Record that the admin paid someone for finished jobs, and mark them paid.

        Every job must be the payee's (directly or through a team) and finished
        (done or verified). The amount is the jobs' values, in cents. A master
        still at done/verified is marked paid along with its copy.
        """
        if not actor.is_admin:
            raise AdminRequired("Only an admin can do that", key="stax.error.admin_only")
        ids = list(dict.fromkeys(i for i in task_ids if i))
        if not ids:
            raise ValidationFailed("Pick at least one job", key="stax.error.jobs_pick_one")
        if len(ids) > MAX_PAYMENT_TASKS:
            raise ValidationFailed(
                f"Max {MAX_PAYMENT_TASKS} jobs per payment",
                key="stax.error.payment_too_many_jobs",
                params={"max": MAX_PAYMENT_TASKS},
            )
        note = (note or "").strip() or None
        if note and len(note) > MAX_PAYMENT_NOTE:
            raise ValidationFailed(
                "Keep the note under 500 characters", key="stax.error.note_under_500"
            )
        payee = await self.repo.active_person(payee_id)
        if payee is None:
            raise NotFound("Person not found", key="stax.error.person_not_found")
        how = method or payee.payment_method
        if how not in PAYMENT_METHODS:
            raise ValidationFailed("Pick how you paid", key="stax.error.payment_method_required")

        payee_teams = set(await self.repo.user_team_ids(scope, payee.id))
        tasks: list[TaskRecord] = []
        for tid in ids:
            task = await self.repo.get_task(scope, tid)
            if task is None:
                raise NotFound("Job not found", key="stax.error.job_not_found")
            if not (
                task.assigned_to_user_id == payee.id
                or (task.assigned_team_id is not None and task.assigned_team_id in payee_teams)
            ):
                if payee.name:
                    raise ValidationFailed(
                        f"“{task.title}” isn't {payee.name}'s job",
                        key="stax.error.payment_not_named_job",
                        params={"title": task.title, "name": payee.name},
                    )
                raise ValidationFailed(
                    f"“{task.title}” isn't their job",
                    key="stax.error.payment_not_their_job",
                    params={"title": task.title},
                )
            if task.status not in ("done", "verified"):
                raise Conflict(
                    f"“{task.title}” isn't finished yet",
                    key="stax.error.payment_job_not_finished",
                    params={"title": task.title},
                )
            tasks.append(task)

        now = self.clock.now()
        amount = sum(t.value_cents or 0 for t in tasks)
        payment_id = await self.repo.insert_payment(
            scope,
            NewPayment(
                payer_id=actor.id,
                payee_id=payee.id,
                amount_cents=amount,
                method=how,
                status="sent",
                external_note=note,
                covers_task_ids=ids,
                paid_at=now,
                created_at=now,
            ),
        )
        for task in tasks:
            await self.repo.update_task(scope, task.id, status="paid", updated_at=now)
            if task.source_task_id:
                master = await self.repo.get_task(scope, task.source_task_id)
                if master is not None and master.status in ("done", "verified"):
                    await self.repo.update_task(scope, master.id, status="paid", updated_at=now)
        await self.audit.record(
            scope,
            "payment.created",
            "payment",
            payment_id,
            {"payeeId": payee.id, "taskIds": ids, "amountCents": amount, "method": how},
        )
        n = len(tasks)
        await self.notifier.notify(
            scope,
            payee.id,
            title=f"💸 You got paid {format_cents(amount) or '$0'}",
            body=f"{n} job{plural(n)} — {how}",
            url="/jobs/earnings",
        )
        return next(p for p in await self.repo.payments(scope, payee.id) if p.id == payment_id)

    async def payments(self, scope: Scope, user: Principal) -> list[PaymentRecord]:
        """Admins see every payment; anyone else, the ones made to them."""
        return await self.repo.payments(scope, None if user.is_admin else user.id)
