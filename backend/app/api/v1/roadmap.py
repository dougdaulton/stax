"""The roadmap: feature ideas and votes (included by projects.py)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from ...adapters.sql.roadmap import SqlRoadmapRepository
from ...domain.roadmap import RoadmapService
from ..deps import Audit, ClockDep, CurrentUser, DbSession, TenantScope
from ..schemas import ApiModel, Ok, Timestamp

router = APIRouter(tags=["roadmap"])


def roadmap_service(s: DbSession, clock: ClockDep, audit: Audit) -> RoadmapService:
    return RoadmapService(SqlRoadmapRepository(s), clock, audit)


Roadmap = Annotated[RoadmapService, Depends(roadmap_service)]


class RoadmapItemOut(ApiModel):
    id: str
    title: str
    description: str | None
    status: str
    up: int
    down: int
    score: int
    my_vote: int
    created_at: Timestamp


class ProposeIn(ApiModel):
    title: str = ""
    description: str | None = None


class VoteIn(ApiModel):
    vote: int = 0


class StatusIn(ApiModel):
    status: str = ""


class Created(ApiModel):
    id: str


@router.get("/roadmap", response_model=list[RoadmapItemOut])
async def list_items(user: CurrentUser, scope: TenantScope, svc: Roadmap) -> list[RoadmapItemOut]:
    return [RoadmapItemOut.model_validate(i) for i in await svc.list(scope, user)]


@router.post("/roadmap", response_model=Created, status_code=201)
async def propose(body: ProposeIn, user: CurrentUser, scope: TenantScope, svc: Roadmap) -> Created:
    return Created(id=await svc.propose(scope, user, body.title, body.description))


@router.put("/roadmap/{item_id}/vote", response_model=Ok)
async def vote(
    item_id: str, body: VoteIn, user: CurrentUser, scope: TenantScope, svc: Roadmap
) -> Ok:
    """+1 or -1 (replacing any earlier vote), or 0 to take it back."""
    await svc.vote(scope, user, item_id, body.vote)
    return Ok()


@router.patch("/roadmap/{item_id}", response_model=Ok)
async def set_status(
    item_id: str, body: StatusIn, user: CurrentUser, scope: TenantScope, svc: Roadmap
) -> Ok:
    await svc.set_status(scope, user, item_id, body.status)
    return Ok()
