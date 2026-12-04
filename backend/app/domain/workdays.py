"""Work days: a dated project with a time window, stacked tasks and invited crew.

The owner (an admin) blocks a day, stacks backlog tasks into it and invites
people. Each invitee accepts, declines or suggests another date; the owner
hears about each answer, and gets a nudge when nobody is left in. The owner
can move the day (every answer resets to "invited") or cancel it (stored as
an archived project). Weather for upcoming days is optional.

The status the screens show maps from the project's: done -> completed,
archived -> declined (cancelled), anything else -> proposed.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Literal, Protocol

from .clock import Clock
from .errors import AdminRequired, NotFound, ValidationFailed
from .models import Principal, Scope
from .ports import AuditLog, Notifier

WorkDayStatus = Literal["proposed", "accepted", "declined", "completed"]
InviteStatus = Literal["invited", "accepted", "declined", "countered"]
RESPONSES: tuple[str, ...] = ("accepted", "declined", "countered")

MAX_FORECAST_DAYS = 16
RECENT_DAYS = 7
MESSAGE_MAX = 2000
MAX_TASKS = 30
MAX_INVITEES = 20

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME = re.compile(r"^\d{2}:\d{2}(:\d{2})?$")


@dataclass(frozen=True)
class DayWeather:
    max_c: float
    min_c: float
    max_f: int
    min_f: int
    precip_probability: float
    summary: str


class WeatherSource(Protocol):
    async def forecast(self, day: date) -> DayWeather | None:
        """The daily forecast, or None (not configured, unreachable). Never raises."""
        ...


class NoWeather:
    """Weather is optional: without STAX_LAT/STAX_LON there is none."""

    async def forecast(self, day: date) -> DayWeather | None:
        return None


def c_to_f(c: float) -> int:
    # Math.round in the TS: halves go up, also for negatives.
    return math.floor(c * 9 / 5 + 32 + 0.5)


def summarize_weather(code: int) -> str:
    """Coarse WMO weather code -> short summary (as the old lib/weather.ts)."""
    if code == 0:
        return "Clear"
    if code in (1, 2):
        return "Partly cloudy"
    if code == 3:
        return "Overcast"
    if code in (45, 48):
        return "Foggy"
    if 51 <= code <= 57:
        return "Drizzle"
    if 61 <= code <= 67 or 80 <= code <= 82:
        return "Rain likely"
    if 71 <= code <= 77 or code in (85, 86):
        return "Snow likely"
    if code >= 95:
        return "Thunderstorms"
    return "Mixed"


def in_forecast_range(day: date, today: date) -> bool:
    return 0 <= (day - today).days <= MAX_FORECAST_DAYS


@dataclass(frozen=True)
class WorkDayTask:
    id: str
    title: str
    value_cents: int | None
    priority: str


@dataclass(frozen=True)
class WorkDayInvite:
    user_id: str
    name: str | None
    status: str
    counter_date: date | None
    counter_note: str | None


@dataclass(frozen=True)
class WorkDayProject:
    """The project row behind a work day."""

    id: str
    date: date | None
    start_time: time | None
    end_time: time | None
    notes: str | None
    status: str
    owner_user_id: str


@dataclass(frozen=True)
class WorkDay:
    id: str
    date: date | None
    start_time: time | None
    end_time: time | None
    message: str | None
    status: WorkDayStatus
    tasks: list[WorkDayTask]
    invites: list[WorkDayInvite]
    # Accepted invites; in an invitee's view, the accepted invites besides theirs.
    accepted_count: int
    weather: DayWeather | None


def to_workday_status(project_status: str) -> WorkDayStatus:
    if project_status == "done":
        return "completed"
    if project_status == "archived":
        return "declined"
    return "proposed"


def friendly_date(d: date) -> str:
    """ "Sat Jul 18" (date-fns "EEE MMM d")."""
    return f"{d:%a} {d:%b} {d.day}"


def fmt_time(t: time | None) -> str:
    return t.strftime("%H:%M") if t else ""


def parse_date(value: str | None, message: str, *, key: str) -> date:
    if not value or not _DATE.match(value):
        raise ValidationFailed(message, key=key)
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationFailed(message, key=key) from exc


def parse_time(value: str | None, message: str, *, key: str) -> time | None:
    if value is None:
        return None
    if not _TIME.match(value):
        raise ValidationFailed(message, key=key)
    try:
        return time.fromisoformat(value if len(value) == 8 else value + ":00")
    except ValueError as exc:
        raise ValidationFailed(message, key=key) from exc


def _dedupe(ids: Sequence[str]) -> list[str]:
    return list(dict.fromkeys(ids))


class WorkDayRepository(Protocol):
    async def recent_workdays(self, scope: Scope, cutoff: date) -> list[WorkDayProject]:
        """Dated work days not done, or dated on/after ``cutoff``; date then creation order."""
        ...

    async def invited_workdays(
        self, scope: Scope, user_id: str, today: date
    ) -> list[WorkDayProject]:
        """Work days dated today or later, not done or cancelled, the person is invited to."""
        ...

    async def tasks_by_project(
        self, scope: Scope, project_ids: Sequence[str]
    ) -> dict[str, list[WorkDayTask]]:
        """Live tasks per project, by priority then age."""
        ...

    async def invites_for(self, project_ids: Sequence[str]) -> dict[str, list[WorkDayInvite]]:
        """Invites with names, by name."""
        ...

    async def plannable_tasks(self, scope: Scope, owner_id: str) -> list[WorkDayTask]: ...

    async def get(self, scope: Scope, project_id: str) -> WorkDayProject | None:
        """Any project (work day or not) in this household."""
        ...

    async def get_owned_workday(
        self, scope: Scope, owner_id: str, project_id: str
    ) -> WorkDayProject | None: ...

    async def active_people(self, user_ids: Sequence[str]) -> set[str]:
        """Which of these ids are people who haven't been deactivated."""
        ...

    async def create_workday(
        self,
        scope: Scope,
        *,
        owner_id: str,
        day: date,
        start: time | None,
        end: time | None,
        message: str | None,
        at: datetime,
    ) -> str: ...

    async def stack_tasks(
        self, scope: Scope, project_id: str, task_ids: Sequence[str], at: datetime
    ) -> None:
        """Point these live household tasks at the work day."""
        ...

    async def add_invites(self, project_id: str, user_ids: Sequence[str], at: datetime) -> None:
        """Idempotent."""
        ...

    async def has_invite(self, project_id: str, user_id: str) -> bool: ...

    async def set_response(
        self,
        project_id: str,
        user_id: str,
        *,
        status: str,
        counter_date: date | None,
        counter_note: str | None,
        at: datetime,
    ) -> None: ...

    async def invite_statuses(self, project_id: str) -> list[str]: ...

    async def invitee_ids(self, project_id: str) -> list[str]: ...

    async def reset_invites(self, project_id: str) -> None:
        """Every invite back to "invited", with no counter-proposal or answer time."""
        ...

    async def update_project(
        self, scope: Scope, project_id: str, at: datetime, **patch: object
    ) -> None: ...


class WorkDayService:
    def __init__(
        self,
        repo: WorkDayRepository,
        clock: Clock,
        audit: AuditLog,
        notifier: Notifier,
        weather: WeatherSource,
    ) -> None:
        self.repo = repo
        self.clock = clock
        self.audit = audit
        self.notifier = notifier
        self.weather = weather

    # ---- reads ----

    async def _weather_by_date(self, rows: Sequence[WorkDayProject]) -> dict[date, DayWeather]:
        today = self.clock.today()
        out: dict[date, DayWeather] = {}
        for d in {r.date for r in rows if r.date and in_forecast_range(r.date, today)}:
            found = await self.weather.forecast(d)
            if found is not None:
                out[d] = found
        return out

    async def _assemble(
        self, scope: Scope, rows: Sequence[WorkDayProject], viewer_id: str | None
    ) -> list[WorkDay]:
        ids = [r.id for r in rows]
        tasks = await self.repo.tasks_by_project(scope, ids)
        invites = await self.repo.invites_for(ids)
        weather = await self._weather_by_date(rows)
        out: list[WorkDay] = []
        for r in rows:
            all_invites = invites.get(r.id, [])
            if viewer_id is None:
                shown = all_invites
                accepted = sum(1 for i in all_invites if i.status == "accepted")
            else:
                shown = [i for i in all_invites if i.user_id == viewer_id]
                accepted = sum(
                    1 for i in all_invites if i.status == "accepted" and i.user_id != viewer_id
                )
            out.append(
                WorkDay(
                    id=r.id,
                    date=r.date,
                    start_time=r.start_time,
                    end_time=r.end_time,
                    message=r.notes,
                    status=to_workday_status(r.status),
                    tasks=tasks.get(r.id, []),
                    invites=shown,
                    accepted_count=accepted,
                    weather=weather.get(r.date) if r.date else None,
                )
            )
        return out

    async def owner_view(self, scope: Scope, user: Principal) -> list[WorkDay]:
        """Work days not done yet, or that happened within the last week."""
        _admin(user)
        cutoff = self.clock.today() - timedelta(days=RECENT_DAYS)
        return await self._assemble(scope, await self.repo.recent_workdays(scope, cutoff), None)

    async def my_invites(self, scope: Scope, user: Principal) -> list[WorkDay]:
        """Upcoming work days the person is invited to; only their own invite is shown."""
        rows = await self.repo.invited_workdays(scope, user.id, self.clock.today())
        return await self._assemble(scope, rows, user.id)

    async def plannable(self, scope: Scope, user: Principal) -> list[WorkDayTask]:
        """Backlog, unassigned work/pool tasks on the owner's master list in no project."""
        _admin(user)
        return await self.repo.plannable_tasks(scope, user.id)

    # ---- owner actions ----

    async def create(
        self,
        scope: Scope,
        user: Principal,
        *,
        day: str,
        start_time: str | None,
        end_time: str | None,
        message: str | None,
        task_ids: Sequence[str],
        invitee_ids: Sequence[str],
    ) -> str:
        _admin(user)
        # The same checks, in the same order, as the old zod schema.
        d = parse_date(day, "Date must be YYYY-MM-DD", key="stax.error.date_format")
        start = parse_time(start_time, "Time must be HH:MM", key="stax.error.time_format")
        end = parse_time(end_time, "Time must be HH:MM", key="stax.error.time_format")
        msg = (message or "").strip()
        if len(msg) > MESSAGE_MAX:
            raise ValidationFailed(
                f"Message must be at most {MESSAGE_MAX} characters",
                key="stax.error.workday_message_too_long",
                params={"max": MESSAGE_MAX},
            )
        if any(not t for t in task_ids) or any(not i for i in invitee_ids):
            raise ValidationFailed("Missing id", key="stax.error.missing_id")
        if len(task_ids) > MAX_TASKS:
            raise ValidationFailed(
                f"Stack at most {MAX_TASKS} jobs",
                key="stax.error.workday_jobs_max",
                params={"max": MAX_TASKS},
            )
        if not invitee_ids:
            raise ValidationFailed(
                "Invite at least one person", key="stax.error.workday_invite_one"
            )
        if len(invitee_ids) > MAX_INVITEES:
            raise ValidationFailed(
                f"Invite at most {MAX_INVITEES} people",
                key="stax.error.workday_invite_max",
                params={"max": MAX_INVITEES},
            )
        if d < self.clock.today():
            raise ValidationFailed(
                "Pick today or a future date", key="stax.error.date_today_or_later"
            )

        invitees = _dedupe(invitee_ids)
        tasks = _dedupe(task_ids)
        if len(await self.repo.active_people(invitees)) != len(invitees):
            raise NotFound(
                "Some of those people aren't in the household",
                key="stax.error.workday_people_unknown",
            )
        now = self.clock.now()
        project_id = await self.repo.create_workday(
            scope,
            owner_id=user.id,
            day=d,
            start=start,
            end=end,
            message=msg or None,
            at=now,
        )
        if tasks:
            await self.repo.stack_tasks(scope, project_id, tasks, now)
        await self.repo.add_invites(project_id, invitees, now)

        n = len(tasks)
        time_part = f"{fmt_time(start)}–{fmt_time(end)} — " if start and end else ""
        for invitee in invitees:
            await self.notifier.notify(
                scope,
                invitee,
                title=f"🛠️ Work day {friendly_date(d)}",
                body=f"{time_part}{n} job{'' if n == 1 else 's'} planned. Can you make it?",
                url="/jobs",
            )
        await self.audit.record(
            scope,
            "workday.created",
            "project",
            project_id,
            {"date": d.isoformat(), "taskCount": n, "inviteeIds": invitees},
        )
        return project_id

    async def reschedule(
        self,
        scope: Scope,
        user: Principal,
        workday_id: str,
        new_date: str,
        *,
        start_time: str | None = None,
        end_time: str | None = None,
        set_start: bool = False,
        set_end: bool = False,
    ) -> None:
        """Move the day. ``set_start``/``set_end`` say whether the times were given at all
        (given as null clears them; not given keeps them)."""
        _admin(user)
        if not workday_id:
            raise ValidationFailed("Missing id", key="stax.error.missing_id")
        d = parse_date(new_date, "Date must be YYYY-MM-DD", key="stax.error.date_format")
        if d < self.clock.today():
            raise ValidationFailed(
                "Pick today or a future date", key="stax.error.date_today_or_later"
            )
        start = parse_time(start_time, "Times must be HH:MM", key="stax.error.times_format")
        end = parse_time(end_time, "Times must be HH:MM", key="stax.error.times_format")
        project = await self.repo.get_owned_workday(scope, user.id, workday_id)
        if project is None:
            raise NotFound("Work day not found", key="stax.error.workday_not_found")

        patch: dict[str, object] = {"date": d, "status": "active"}
        if set_start:
            patch["start_time"] = start
        if set_end:
            patch["end_time"] = end
        await self.repo.update_project(scope, project.id, self.clock.now(), **patch)
        # A new date needs fresh answers from everyone.
        await self.repo.reset_invites(project.id)
        for invitee in await self.repo.invitee_ids(project.id):
            await self.notifier.notify(
                scope,
                invitee,
                title=f"📅 Work day moved to {friendly_date(d)}",
                body="Can you make the new date?",
                url="/jobs",
            )
        await self.audit.record(
            scope, "workday.rescheduled", "project", project.id, {"to": d.isoformat()}
        )

    async def cancel(self, scope: Scope, user: Principal, workday_id: str) -> None:
        _admin(user)
        if not workday_id:
            raise ValidationFailed("Missing id", key="stax.error.missing_id")
        project = await self.repo.get_owned_workday(scope, user.id, workday_id)
        if project is None:
            raise NotFound("Work day not found", key="stax.error.workday_not_found")
        # archived == cancelled by the owner, for a work day.
        await self.repo.update_project(scope, project.id, self.clock.now(), status="archived")
        day = friendly_date(project.date or self.clock.today())
        for invitee in await self.repo.invitee_ids(project.id):
            await self.notifier.notify(
                scope,
                invitee,
                title=f"🚫 Work day {day} is cancelled",
                body="No need to do anything — the day is off.",
                url="/jobs",
            )
        await self.audit.record(
            scope,
            "workday.cancelled",
            "project",
            project.id,
            {"date": project.date.isoformat() if project.date else None},
        )

    # ---- invitee action ----

    async def respond(
        self,
        scope: Scope,
        user: Principal,
        workday_id: str,
        response: str,
        counter_date: str | None = None,
        counter_note: str | None = None,
    ) -> None:
        if not workday_id:
            raise ValidationFailed("Missing id", key="stax.error.missing_id")
        if response not in RESPONSES:
            raise ValidationFailed("Invalid response", key="stax.error.response_invalid")
        is_counter = response == "countered"
        suggested: date | None = None
        if is_counter:
            suggested = parse_date(
                counter_date,
                "Pick a date to suggest",
                key="stax.error.workday_counter_date_required",
            )
            if suggested < self.clock.today():
                raise ValidationFailed(
                    "Suggested date must be today or later",
                    key="stax.error.workday_counter_date_past",
                )

        if not await self.repo.has_invite(workday_id, user.id):
            raise NotFound(
                "You're not invited to this work day", key="stax.error.workday_not_invited"
            )
        project = await self.repo.get(scope, workday_id)
        if project is None:
            raise NotFound("Work day not found", key="stax.error.workday_not_found")
        if project.status == "archived":
            raise ValidationFailed(
                "This work day was cancelled", key="stax.error.workday_cancelled"
            )

        note = (counter_note or "").strip()[:MESSAGE_MAX] or None
        await self.repo.set_response(
            workday_id,
            user.id,
            status=response,
            counter_date=suggested if is_counter else None,
            counter_note=note if is_counter else None,
            at=self.clock.now(),
        )

        name = user.name or "Someone"
        day = friendly_date(project.date or self.clock.today())
        owner = project.owner_user_id
        if response == "accepted":
            title, body = f"✅ {name} is in for {day}", "Tap to see who's coming."
        elif response == "declined":
            title, body = f"❌ {name} can't make {day}", "Tap to see responses."
        else:
            assert suggested is not None
            title = f"🔄 {name} suggests {friendly_date(suggested)}"
            body = (counter_note or "").strip() or "Tap to review the counter-proposal."
        await self.notifier.notify(scope, owner, title=title, body=body, url="/workdays")

        # Nobody left in (no one invited or accepted): nudge the owner to reschedule.
        statuses = await self.repo.invite_statuses(workday_id)
        if not any(s in ("invited", "accepted") for s in statuses):
            await self.notifier.notify(
                scope,
                owner,
                title=f"Everyone's out for {day}",
                body="Tap to reschedule",
                url="/workdays",
            )

        meta: dict[str, object] = {"response": response}
        if is_counter and suggested is not None:
            meta["counterDate"] = suggested.isoformat()
        await self.audit.record(scope, "workday.responded", "project", workday_id, meta)


def _admin(user: Principal) -> None:
    if not user.is_admin:
        raise AdminRequired("Only an admin can do that", key="stax.error.admin_only")
