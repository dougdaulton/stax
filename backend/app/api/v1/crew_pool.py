"""The Pool: open jobs and the claims people send for them."""

from __future__ import annotations

from fastapi import APIRouter, status

from ...domain.pool import ClaimView
from ..deps import CurrentUser, TenantScope
from ..schemas import ApiModel, Ok, Timestamp
from ..task_schema import TaskOut, task_out
from .crew_deps import Pool

router = APIRouter(prefix="/pool", tags=["crew"])


class ClaimTaskOut(ApiModel):
    id: str
    title: str
    value_cents: int | None


class ClaimOut(ApiModel):
    id: str
    claimer_user_id: str
    claimer_name: str | None
    message: str | None
    status: str
    response_message: str | None
    created_at: Timestamp
    tasks: list[ClaimTaskOut]
    total_cents: int


class ClaimIn(ApiModel):
    task_ids: list[str] = []
    message: str | None = None


class ClaimCreated(ApiModel):
    claim_id: str


class DeclineIn(ApiModel):
    reply: str | None = None


def _claims(rows: list[ClaimView]) -> list[ClaimOut]:
    return [ClaimOut.model_validate(c) for c in rows]


@router.get("/tasks", response_model=list[TaskOut])
async def pool_tasks(user: CurrentUser, scope: TenantScope, pool: Pool):
    """Claimable jobs, minus the ones a pending claim is holding."""
    return [task_out(t) for t in await pool.board(scope)]


@router.get("/held", response_model=list[str])
async def held_task_ids(user: CurrentUser, scope: TenantScope, pool: Pool):
    return sorted(await pool.held(scope))


@router.get("/claims/mine", response_model=list[ClaimOut])
async def my_claims(user: CurrentUser, scope: TenantScope, pool: Pool):
    return _claims(await pool.my_claims(scope, user))


@router.get("/claims/pending", response_model=list[ClaimOut])
async def pending_claims(user: CurrentUser, scope: TenantScope, pool: Pool):
    """The admin's review queue, oldest first."""
    return _claims(await pool.pending_claims(scope, user))


@router.post("/claims", response_model=ClaimCreated, status_code=status.HTTP_201_CREATED)
async def claim(body: ClaimIn, user: CurrentUser, scope: TenantScope, pool: Pool):
    return ClaimCreated(claim_id=await pool.claim(scope, user, body.task_ids, body.message))


@router.post("/claims/{claim_id}/cancel", response_model=Ok)
async def cancel_claim(claim_id: str, user: CurrentUser, scope: TenantScope, pool: Pool):
    await pool.cancel(scope, user, claim_id)
    return Ok()


@router.post("/claims/{claim_id}/approve", response_model=Ok)
async def approve_claim(claim_id: str, user: CurrentUser, scope: TenantScope, pool: Pool):
    await pool.approve(scope, user, claim_id)
    return Ok()


@router.post("/claims/{claim_id}/decline", response_model=Ok)
async def decline_claim(
    claim_id: str,
    user: CurrentUser,
    scope: TenantScope,
    pool: Pool,
    body: DeclineIn | None = None,
):
    await pool.decline(scope, user, claim_id, body.reply if body else None)
    return Ok()
