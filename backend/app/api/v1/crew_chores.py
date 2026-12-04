"""Chores, allowance and the Family circle."""

from __future__ import annotations

from fastapi import APIRouter, status

from ...domain.chores import ChoreView
from ..deps import CurrentUser, TenantScope
from ..schemas import ApiModel, Ok
from ..task_schema import TaskOut, task_out
from .crew_deps import Chores

router = APIRouter(prefix="/chores", tags=["crew"])


class ChoreOut(TaskOut):
    completed_by_user_id: str | None
    completed_by_name: str | None


class AllowanceOut(ApiModel):
    user_id: str
    name: str | None
    total_cents: int
    last30_cents: int


class MemberOut(ApiModel):
    id: str
    name: str | None


class FamilyOut(ApiModel):
    team_id: str
    list_id: str
    members: list[MemberOut]
    owner_ids: list[str]
    is_member: bool


class MembershipOut(ApiModel):
    member: bool


class ChoreIn(ApiModel):
    input: str = ""


class ChoreCreated(ApiModel):
    id: str


class CompletedOut(ApiModel):
    spawned_task_id: str | None


class UrgentIn(ApiModel):
    urgent: bool


def _chore(c: ChoreView) -> ChoreOut:
    base = task_out(c.task).model_dump()
    return ChoreOut(
        **base,
        completed_by_user_id=c.completed_by_user_id,
        completed_by_name=c.completed_by_name,
    )


@router.get("", response_model=list[ChoreOut])
async def list_chores(user: CurrentUser, scope: TenantScope, chores: Chores):
    """Open chores, then the ones done this week (Family circle only)."""
    return [_chore(c) for c in await chores.chores(scope, user)]


@router.get("/allowance", response_model=list[AllowanceOut])
async def allowance(user: CurrentUser, scope: TenantScope, chores: Chores):
    """Allowance earned per family member, all time and the last 30 days, in cents."""
    return [AllowanceOut.model_validate(t) for t in await chores.allowance(scope, user)]


@router.get("/family", response_model=FamilyOut)
async def family(user: CurrentUser, scope: TenantScope, chores: Chores):
    """The Family circle (made on first use), who is in it, and its admins."""
    circle = await chores.circle(scope)
    return FamilyOut(
        team_id=circle.team_id,
        list_id=circle.list_id,
        members=[MemberOut.model_validate(m) for m in await chores.members(scope)],
        owner_ids=await chores.owner_ids(),
        is_member=await chores.is_member(scope, user.id),
    )


@router.get("/family/membership/{user_id}", response_model=MembershipOut)
async def membership(user_id: str, user: CurrentUser, scope: TenantScope, chores: Chores):
    return MembershipOut(member=await chores.is_member(scope, user_id))


@router.post("", response_model=ChoreCreated, status_code=status.HTTP_201_CREATED)
async def add_chore(body: ChoreIn, user: CurrentUser, scope: TenantScope, chores: Chores):
    """Quick-add syntax: ``Feed cat $2 every:day due:today #pets``."""
    return ChoreCreated(id=await chores.add(scope, user, body.input))


@router.post("/{task_id}/complete", response_model=CompletedOut)
async def complete_chore(task_id: str, user: CurrentUser, scope: TenantScope, chores: Chores):
    return CompletedOut(spawned_task_id=await chores.complete(scope, user, task_id))


@router.post("/{task_id}/undo", response_model=Ok)
async def undo_chore(task_id: str, user: CurrentUser, scope: TenantScope, chores: Chores):
    await chores.undo(scope, user, task_id)
    return Ok()


@router.post("/{task_id}/quiet", response_model=Ok)
async def quiet_chore(task_id: str, user: CurrentUser, scope: TenantScope, chores: Chores):
    await chores.quiet(scope, user, task_id)
    return Ok()


@router.post("/{task_id}/urgent", response_model=Ok)
async def set_chore_urgent(
    task_id: str, body: UrgentIn, user: CurrentUser, scope: TenantScope, chores: Chores
):
    await chores.set_urgent(scope, user, task_id, body.urgent)
    return Ok()


@router.delete("/{task_id}", response_model=Ok)
async def delete_chore(task_id: str, user: CurrentUser, scope: TenantScope, chores: Chores):
    await chores.delete(scope, user, task_id)
    return Ok()
