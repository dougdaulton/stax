"""Tasks, tags, lists, the matrix, patterns and the calendar (rules: domain/tasks.py).

Bodies validate only their shape here; the limits and messages the screens
show ("Title is required", "Invalid status", ...) come from the core, so a
direct API caller gets the same answers as the old server actions gave.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from ...adapters.sql.tasks import SqlTaskRepository
from ...domain.rules import PRIORITIES, TASK_STATUSES
from ...domain.tasks import (
    QUADRANTS,
    CalEvent,
    PatternSeries,
    TaskFilters,
    TaskService,
    month_grid,
    parse_date,
    parse_month,
)
from ..deps import Audit, ClockDep, CurrentUser, DbSession, TenantScope
from ..schemas import ApiModel, Ok
from ..task_schema import TagOut, TaskOut, task_out
from .crew_deps import Crew

router = APIRouter(tags=["tasks"])


def task_service(s: DbSession, clock: ClockDep, audit: Audit, crew: Crew) -> TaskService:
    # The crew rules hand a recurring task's next instance to whoever had the last one.
    return TaskService(SqlTaskRepository(s, clock), clock, audit, assigner=crew)


Tasks = Annotated[TaskService, Depends(task_service)]

# ---------------------------------------------------------------- bodies


class TaskFormIn(ApiModel):
    """The edit form (``TaskFormData``). On PATCH only the keys sent are changed."""

    title: str | None = None
    notes: str | None = None
    kind: str | None = None
    category: str | None = None
    color: str | None = None
    priority: str | None = None
    value_cents: int | None = None
    due_date: str | None = None
    recurrence_rule: str | None = None
    days_of_week: list[int] | None = None
    urgent: bool | None = None
    prioritization_model: str | None = None
    delay_consequence: str | None = None
    photo_required: bool | None = None
    tags: list[str] | None = None


class QuickAddIn(ApiModel):
    text: str = ""


class StatusIn(ApiModel):
    status: str


class BulkStatusIn(ApiModel):
    ids: list[str]
    status: str


class ColorIn(ApiModel):
    color: str | None = None


class ImportRowIn(ApiModel):
    title: str | None = None
    category: str | None = None
    priority: str | None = None
    value_cents: int | None = None
    tags: list[str] | None = None
    due_date: str | None = None
    recurrence: str | None = None
    kind: str | None = None


class ImportIn(ApiModel):
    rows: list[ImportRowIn]


class PreviewIn(ApiModel):
    text: str = ""


class PersonalListIn(ApiModel):
    user_id: str | None = None
    name: str | None = None


# ---------------------------------------------------------------- responses


class IdOut(ApiModel):
    id: str


class BulkOut(ApiModel):
    updated: int
    failed: int


class ImportOut(ApiModel):
    created: int


class DraftOut(ApiModel):
    """A parsed quick-add line (the import preview's row)."""

    title: str
    category: str | None
    priority: str
    value_cents: int | None
    tags: list[str]
    due_date: date | None
    recurrence: str | None


class UnfiledOut(ApiModel):
    id: str
    title: str
    status: str


class QuadrantOut(ApiModel):
    quadrant: str
    tasks: list[TaskOut]


class MatrixOut(ApiModel):
    model: str
    quadrants: list[QuadrantOut]


class OccurrenceOut(ApiModel):
    id: str
    due_date: date
    was_late: bool


class PatternOut(ApiModel):
    series_id: str
    title: str
    assignee_name: str | None
    occurrences: list[OccurrenceOut]
    on_time_count: int
    total: int


class CalEventOut(ApiModel):
    date: date
    type: str
    id: str
    title: str
    href: str
    value_cents: int | None


class CalendarOut(ApiModel):
    month: str  # YYYY-MM
    start: date
    end: date
    events: list[CalEventOut]


def _events(events: list[CalEvent]) -> list[CalEventOut]:
    return [CalEventOut.model_validate(e) for e in events]


def _pattern(p: PatternSeries) -> PatternOut:
    return PatternOut.model_validate(p)


# ---------------------------------------------------------------- tasks: reads

_STATUS_FILTERS = ("open", "all", *TASK_STATUSES)
_SORTS = ("score", "due", "created", "value")


@router.get("/tasks", response_model=list[TaskOut])
async def list_tasks(
    scope: TenantScope,
    user: CurrentUser,
    svc: Tasks,
    status: str = "open",
    priority: str | None = None,
    category: str | None = None,
    tag: str | None = None,
    q: str | None = None,
    needs: str | None = None,
    sort: str = "score",
) -> list[TaskOut]:
    """The admin's master list, filtered and sorted (unknown values fall back to defaults)."""
    filters = TaskFilters(
        status=status if status in _STATUS_FILTERS else "open",
        priority=priority if priority in PRIORITIES else None,
        category=category or None,
        tag=tag or None,
        search=(q or "").strip() or None,
        needs_assignment=needs == "1",
        sort=sort if sort in _SORTS else "score",
    )
    return [task_out(v) for v in await svc.list_master(scope, user, filters)]


@router.get("/tasks/categories", response_model=list[str])
async def categories(scope: TenantScope, user: CurrentUser, svc: Tasks) -> list[str]:
    return await svc.categories(scope, user)


@router.get("/tasks/unfiled", response_model=list[UnfiledOut])
async def unfiled(scope: TenantScope, user: CurrentUser, svc: Tasks) -> list[UnfiledOut]:
    return [UnfiledOut.model_validate(t) for t in await svc.unfiled(scope, user)]


@router.get("/tasks/prioritization", response_model=list[TaskOut])
async def prioritization(scope: TenantScope, user: CurrentUser, svc: Tasks) -> list[TaskOut]:
    """Everyone's own open tasks (the matrix's source)."""
    return [task_out(v) for v in await svc.prioritization(scope, user)]


# ---------------------------------------------------------------- tasks: writes


@router.post("/tasks", response_model=IdOut, status_code=201)
async def create_task(body: TaskFormIn, scope: TenantScope, user: CurrentUser, svc: Tasks) -> IdOut:
    return IdOut(id=await svc.create(scope, user, body.model_dump(exclude_unset=True)))


@router.post("/tasks/quick-add", response_model=IdOut, status_code=201)
async def quick_add(body: QuickAddIn, scope: TenantScope, user: CurrentUser, svc: Tasks) -> IdOut:
    return IdOut(id=await svc.quick_add(scope, user, body.text))


@router.post("/tasks/bulk-status", response_model=BulkOut)
async def bulk_status(
    body: BulkStatusIn, scope: TenantScope, user: CurrentUser, svc: Tasks
) -> BulkOut:
    updated, failed = await svc.bulk_set_status(scope, user, body.ids, body.status)
    return BulkOut(updated=updated, failed=failed)


@router.post("/tasks/import/preview", response_model=list[DraftOut])
async def import_preview(body: PreviewIn, user: CurrentUser, svc: Tasks) -> list[DraftOut]:
    """Parse a pasted list without saving it (dates relative to the household's today)."""
    return [DraftOut.model_validate(d) for d in svc.preview_import(user, body.text)]


@router.post("/tasks/import", response_model=ImportOut, status_code=201)
async def import_tasks(
    body: ImportIn, scope: TenantScope, user: CurrentUser, svc: Tasks
) -> ImportOut:
    rows: list[dict[str, Any]] = [r.model_dump() for r in body.rows]
    return ImportOut(created=await svc.import_rows(scope, user, rows))


@router.get("/tasks/{task_id}", response_model=TaskOut)
async def get_task(task_id: str, scope: TenantScope, user: CurrentUser, svc: Tasks) -> TaskOut:
    """Admins: a task they own. Others: a task assigned to them. Anything else is a 404."""
    return task_out(await svc.get(scope, user, task_id))


@router.patch("/tasks/{task_id}", response_model=Ok)
async def update_task(
    task_id: str, body: TaskFormIn, scope: TenantScope, user: CurrentUser, svc: Tasks
) -> Ok:
    await svc.update(scope, user, task_id, body.model_dump(exclude_unset=True))
    return Ok()


@router.delete("/tasks/{task_id}", response_model=Ok)
async def delete_task(task_id: str, scope: TenantScope, user: CurrentUser, svc: Tasks) -> Ok:
    await svc.delete(scope, user, task_id)
    return Ok()


@router.post("/tasks/{task_id}/status", response_model=Ok)
async def set_status(
    task_id: str, body: StatusIn, scope: TenantScope, user: CurrentUser, svc: Tasks
) -> Ok:
    await svc.set_status(scope, user, task_id, body.status)
    return Ok()


@router.post("/tasks/{task_id}/color", response_model=Ok)
async def set_color(
    task_id: str, body: ColorIn, scope: TenantScope, user: CurrentUser, svc: Tasks
) -> Ok:
    await svc.set_color(scope, user, task_id, body.color)
    return Ok()


@router.post("/tasks/{task_id}/quiet", response_model=Ok)
async def quiet(task_id: str, scope: TenantScope, user: CurrentUser, svc: Tasks) -> Ok:
    await svc.quiet(scope, user, task_id)
    return Ok()


# ---------------------------------------------------------------- tags and lists


@router.get("/tags", response_model=list[TagOut])
async def tags(scope: TenantScope, _: CurrentUser, svc: Tasks) -> list[TagOut]:
    return [TagOut.model_validate(t) for t in await svc.tags(scope)]


@router.post("/lists/master", response_model=IdOut)
async def ensure_master_list(scope: TenantScope, user: CurrentUser, svc: Tasks) -> IdOut:
    """The admin's master list, made on first use."""
    return IdOut(id=await svc.ensure_master_list(scope, user))


@router.post("/lists/personal", response_model=IdOut)
async def ensure_personal_list(
    body: PersonalListIn, scope: TenantScope, user: CurrentUser, svc: Tasks
) -> IdOut:
    """A person's own list (yours, or anyone's for an admin), made on first use."""
    return IdOut(id=await svc.ensure_personal_list(scope, user, body.user_id, body.name))


# ---------------------------------------------------------------- matrix, patterns, calendar


@router.get("/matrix", response_model=MatrixOut)
async def matrix(
    scope: TenantScope, user: CurrentUser, svc: Tasks, model: str = "eisenhower"
) -> MatrixOut:
    """Your open tasks of one model in the four quadrants (do now, schedule, delegate, drop)."""
    view = await svc.matrix(scope, user, model)
    return MatrixOut(
        model=view.model,
        quadrants=[
            QuadrantOut(quadrant=q, tasks=[task_out(v) for v in view.quadrants[q]])
            for q in QUADRANTS
        ],
    )


@router.get("/patterns", response_model=list[PatternOut])
async def patterns(scope: TenantScope, user: CurrentUser, svc: Tasks) -> list[PatternOut]:
    """Recurring series with enough history: the last 10 occurrences each (admins only)."""
    return [_pattern(p) for p in await svc.patterns(scope, user)]


@router.get("/calendar", response_model=CalendarOut)
async def calendar_month(
    scope: TenantScope,
    user: CurrentUser,
    svc: Tasks,
    clock: ClockDep,
    m: Annotated[str | None, Query(description="YYYY-MM; this month when absent")] = None,
) -> CalendarOut:
    """One month's grid (Sunday-first weeks, so neighbouring days show too) and its events."""
    month = parse_month(m, clock.today())
    start, end = month_grid(month)
    return CalendarOut(
        month=month.strftime("%Y-%m"),
        start=start,
        end=end,
        events=_events(await svc.calendar(scope, user, start, end)),
    )


@router.get("/calendar/events", response_model=list[CalEventOut])
async def calendar_events(
    scope: TenantScope,
    user: CurrentUser,
    svc: Tasks,
    start: Annotated[str, Query(alias="from")],
    end: Annotated[str, Query(alias="to")],
) -> list[CalEventOut]:
    """Events between two dates (inclusive)."""
    first, last = parse_date(start), parse_date(end)
    assert first is not None and last is not None
    return _events(await svc.calendar(scope, user, first, last))
