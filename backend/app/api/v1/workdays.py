"""Work days: the owner's planner, the crew's invites, responses (included by projects.py)."""

from __future__ import annotations

from datetime import date as Date
from datetime import time as Time
from typing import Annotated

from fastapi import APIRouter, Depends

from ...adapters.sql.workdays import SqlWorkDayRepository
from ...adapters.standalone.weather import OpenMeteoWeather
from ...domain.workdays import NoWeather, WeatherSource, WorkDay, WorkDayService
from ..deps import Audit, ClockDep, ContainerDep, CurrentUser, DbSession, NotifierDep, TenantScope
from ..schemas import ApiModel, Ok

router = APIRouter(tags=["workdays"])


def weather_source(c: ContainerDep) -> WeatherSource:
    """Open-Meteo when STAX_LAT and STAX_LON are set; otherwise no weather at all."""
    s = c.settings
    if s.stax_lat is None or s.stax_lon is None:
        return NoWeather()
    return OpenMeteoWeather(c.http, s.stax_lat, s.stax_lon)


def workday_service(
    s: DbSession,
    clock: ClockDep,
    audit: Audit,
    notifier: NotifierDep,
    weather: Annotated[WeatherSource, Depends(weather_source)],
) -> WorkDayService:
    return WorkDayService(SqlWorkDayRepository(s), clock, audit, notifier, weather)


WorkDays = Annotated[WorkDayService, Depends(workday_service)]


class WeatherOut(ApiModel):
    max_c: float
    min_c: float
    max_f: int
    min_f: int
    precip_probability: float
    summary: str


class WorkDayTaskOut(ApiModel):
    id: str
    title: str
    value_cents: int | None
    priority: str


class WorkDayInviteOut(ApiModel):
    user_id: str
    name: str | None
    status: str
    counter_date: Date | None
    counter_note: str | None


class WorkDayOut(ApiModel):
    id: str
    date: str  # YYYY-MM-DD ("" never happens for listed days; kept for the old DTO)
    start_time: Time | None
    end_time: Time | None
    message: str | None
    status: str
    tasks: list[WorkDayTaskOut]
    invites: list[WorkDayInviteOut]
    accepted_count: int
    weather: WeatherOut | None


class WorkDayIn(ApiModel):
    # Plain values: the service checks them in the old order with the old messages.
    date: str = ""
    start_time: str | None = None
    end_time: str | None = None
    message: str | None = None
    task_ids: list[str] = []
    invitee_ids: list[str] = []


class ResponseIn(ApiModel):
    response: str = ""
    counter_date: str | None = None
    counter_note: str | None = None


class RescheduleIn(ApiModel):
    date: str = ""
    start_time: str | None = None
    end_time: str | None = None


class Created(ApiModel):
    id: str


def _out(d: WorkDay) -> WorkDayOut:
    return WorkDayOut(
        id=d.id,
        date=d.date.isoformat() if d.date else "",
        start_time=d.start_time,
        end_time=d.end_time,
        message=d.message,
        status=d.status,
        tasks=[WorkDayTaskOut.model_validate(t) for t in d.tasks],
        invites=[WorkDayInviteOut.model_validate(i) for i in d.invites],
        accepted_count=d.accepted_count,
        weather=WeatherOut.model_validate(d.weather) if d.weather else None,
    )


@router.get("/workdays", response_model=list[WorkDayOut])
async def list_workdays(user: CurrentUser, scope: TenantScope, svc: WorkDays) -> list[WorkDayOut]:
    """Admin: upcoming work days and those from the last week, with every invite."""
    return [_out(d) for d in await svc.owner_view(scope, user)]


@router.get("/workdays/invites", response_model=list[WorkDayOut])
async def my_invites(user: CurrentUser, scope: TenantScope, svc: WorkDays) -> list[WorkDayOut]:
    """Upcoming work days you're invited to (only your own invite is included)."""
    return [_out(d) for d in await svc.my_invites(scope, user)]


@router.get("/workdays/plannable", response_model=list[WorkDayTaskOut])
async def plannable(user: CurrentUser, scope: TenantScope, svc: WorkDays) -> list[WorkDayTaskOut]:
    return [WorkDayTaskOut.model_validate(t) for t in await svc.plannable(scope, user)]


@router.post("/workdays", response_model=Created, status_code=201)
async def create_workday(
    body: WorkDayIn, user: CurrentUser, scope: TenantScope, svc: WorkDays
) -> Created:
    project_id = await svc.create(
        scope,
        user,
        day=body.date,
        start_time=body.start_time,
        end_time=body.end_time,
        message=body.message,
        task_ids=body.task_ids,
        invitee_ids=body.invitee_ids,
    )
    return Created(id=project_id)


@router.post("/workdays/{workday_id}/respond", response_model=Ok)
async def respond(
    workday_id: str, body: ResponseIn, user: CurrentUser, scope: TenantScope, svc: WorkDays
) -> Ok:
    await svc.respond(scope, user, workday_id, body.response, body.counter_date, body.counter_note)
    return Ok()


@router.post("/workdays/{workday_id}/reschedule", response_model=Ok)
async def reschedule(
    workday_id: str, body: RescheduleIn, user: CurrentUser, scope: TenantScope, svc: WorkDays
) -> Ok:
    """Times left out stay as they are; times sent as null are cleared."""
    given = body.model_fields_set
    await svc.reschedule(
        scope,
        user,
        workday_id,
        body.date,
        start_time=body.start_time,
        end_time=body.end_time,
        set_start="start_time" in given,
        set_end="end_time" in given,
    )
    return Ok()


@router.post("/workdays/{workday_id}/cancel", response_model=Ok)
async def cancel(workday_id: str, user: CurrentUser, scope: TenantScope, svc: WorkDays) -> Ok:
    await svc.cancel(scope, user, workday_id)
    return Ok()
