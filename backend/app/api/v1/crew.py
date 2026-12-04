"""Crew API: assignments, the worker's jobs and earnings, payments.

Pool, chores, comments and media live in sibling modules and are included here,
so ``router`` stays the one thing ``api/app.py`` mounts for the crew domain.
"""

from __future__ import annotations

from fastapi import APIRouter, status

from ...domain.crew import KEEP, AssignRequest, Earnings, JobBoard, PaymentRecord
from ..deps import CurrentUser, TenantScope
from ..schemas import ApiModel, Ok, Timestamp
from ..task_schema import TaskOut, task_out
from . import crew_chores, crew_comments, crew_media, crew_pool
from .crew_deps import Crew
from .tasks import Tasks

router = APIRouter(tags=["crew"])


# ---------------------------------------------------------------- schemas


class AssignIn(ApiModel):
    task_id: str = ""
    user_id: str | None = None
    team_id: str | None = None
    # Left out = keep the master's value; null = clear it.
    value_cents: int | None = None
    due_date: str | None = None
    instructions: str | None = None
    photo_required: bool | None = None


class AssignOut(ApiModel):
    assigned_task_id: str


class SplitIn(ApiModel):
    user_ids: list[str] = []


class SplitOut(ApiModel):
    created: int


class CompleteIn(ApiModel):
    note: str | None = None


class JobBoardOut(ApiModel):
    today: list[TaskOut]
    upcoming: list[TaskOut]
    done: list[TaskOut]


class PendingOut(ApiModel):
    tasks: list[TaskOut]
    total_cents: int


class PaidOut(ApiModel):
    tasks: list[TaskOut]
    total_cents: int
    last30_cents: int


class EarningsOut(ApiModel):
    pending: PendingOut
    paid: PaidOut


class PaymentIn(ApiModel):
    payee_id: str
    task_ids: list[str] = []
    method: str | None = None
    note: str | None = None


class PaymentOut(ApiModel):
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
    paid_at: Timestamp | None
    created_at: Timestamp


def _board(b: JobBoard) -> JobBoardOut:
    return JobBoardOut(
        today=[task_out(t) for t in b.today],
        upcoming=[task_out(t) for t in b.upcoming],
        done=[task_out(t) for t in b.done],
    )


def _earnings(e: Earnings) -> EarningsOut:
    return EarningsOut(
        pending=PendingOut(
            tasks=[task_out(t) for t in e.pending.tasks], total_cents=e.pending.total_cents
        ),
        paid=PaidOut(
            tasks=[task_out(t) for t in e.paid.tasks],
            total_cents=e.paid.total_cents,
            last30_cents=e.paid.last30_cents,
        ),
    )


def _payment(p: PaymentRecord) -> PaymentOut:
    return PaymentOut.model_validate(p)


# ---------------------------------------------------------------- assignments


@router.post("/assignments", response_model=AssignOut)
async def assign_task(body: AssignIn, user: CurrentUser, scope: TenantScope, crew: Crew):
    """Hand a master task to one person or one team (admin)."""
    given = body.model_fields_set
    req = AssignRequest(
        task_id=body.task_id,
        user_id=body.user_id or None,
        team_id=body.team_id or None,
        value_cents=body.value_cents if "value_cents" in given else KEEP,
        due_date=body.due_date if "due_date" in given else KEEP,
        instructions=body.instructions,
        photo_required=body.photo_required,
    )
    return AssignOut(assigned_task_id=await crew.assign(scope, user, req))


@router.delete("/assignments/{task_id}", response_model=Ok)
async def unassign_task(task_id: str, user: CurrentUser, scope: TenantScope, crew: Crew):
    await crew.unassign(scope, user, task_id)
    return Ok()


@router.post("/assignments/{task_id}/split", response_model=SplitOut)
async def split_team_task(
    task_id: str, body: SplitIn, user: CurrentUser, scope: TenantScope, crew: Crew
):
    """Give chosen team members their own copies; the team task goes away (admin)."""
    return SplitOut(created=await crew.split_team_task(scope, user, task_id, body.user_ids))


# ---------------------------------------------------------------- jobs


@router.get("/jobs", response_model=JobBoardOut)
async def my_jobs(user: CurrentUser, scope: TenantScope, crew: Crew):
    """Today (due, overdue or undated), up next, and done in the last 7 days."""
    return _board(await crew.my_jobs(scope, user))


@router.get("/jobs/earnings", response_model=EarningsOut)
async def my_earnings(user: CurrentUser, scope: TenantScope, crew: Crew):
    return _earnings(await crew.my_earnings(scope, user))


@router.get("/jobs/{task_id}", response_model=TaskOut)
async def my_job(task_id: str, user: CurrentUser, scope: TenantScope, crew: Crew):
    return task_out(await crew.my_job(scope, user, task_id))


@router.post("/jobs/{task_id}/start", response_model=Ok)
async def start_job(task_id: str, user: CurrentUser, scope: TenantScope, crew: Crew):
    await crew.start_job(scope, user, task_id)
    return Ok()


@router.post("/jobs/{task_id}/complete", response_model=Ok)
async def complete_job(
    task_id: str,
    user: CurrentUser,
    scope: TenantScope,
    crew: Crew,
    tasks: Tasks,
    body: CompleteIn | None = None,
):
    """Mark done (a proof photo first, when the job asks for one).

    Finishing a recurring job starts the series' next instance, assigned to the
    same person or team.
    """
    master_id = await crew.complete_job(scope, user, task_id, body.note if body else None)
    if master_id:
        await tasks.continue_series(scope, master_id, completed_by=user.id)
    return Ok()


@router.post("/jobs/{task_id}/reopen", response_model=Ok)
async def reopen_job(task_id: str, user: CurrentUser, scope: TenantScope, crew: Crew):
    await crew.reopen_job(scope, user, task_id)
    return Ok()


@router.post("/jobs/{task_id}/mirror", response_model=Ok)
async def mirror_to_master(
    task_id: str, user: CurrentUser, scope: TenantScope, crew: Crew, tasks: Tasks
):
    """Carry a copy's status back to its master (the job actions already do this)."""
    master_id = await crew.mirror_to_master(scope, user, task_id)
    if master_id:
        await tasks.continue_series(scope, master_id, completed_by=user.id)
    return Ok()


# ---------------------------------------------------------------- payments


@router.get("/payments", response_model=list[PaymentOut])
async def list_payments(user: CurrentUser, scope: TenantScope, crew: Crew):
    """Admins: every payment. Anyone else: the payments made to them."""
    return [_payment(p) for p in await crew.payments(scope, user)]


@router.post("/payments", response_model=PaymentOut, status_code=status.HTTP_201_CREATED)
async def mark_paid(body: PaymentIn, user: CurrentUser, scope: TenantScope, crew: Crew):
    """Record paying someone for finished jobs; the jobs become paid (admin)."""
    payment = await crew.mark_paid(
        scope,
        user,
        payee_id=body.payee_id,
        task_ids=body.task_ids,
        method=body.method,
        note=body.note,
    )
    return _payment(payment)


for _sub in (crew_pool.router, crew_chores.router, crew_comments.router, crew_media.router):
    router.include_router(_sub)
