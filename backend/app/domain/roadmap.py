"""The roadmap: proposed features the household votes up or down.

Anyone signed in can see the items, vote (+1 or -1, one vote each, changeable,
0 takes it back) and propose a feature. Only an admin moves an item through
proposed -> planned -> building -> shipped (or declined). The list is ordered
by status (what is being built first), then by score.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from .clock import Clock
from .errors import AdminRequired, NotFound, ValidationFailed
from .models import Principal, Scope
from .ports import AuditLog

ROADMAP_STATUSES: tuple[str, ...] = ("proposed", "planned", "building", "shipped", "declined")
_STATUS_ORDER = {s: i for i, s in enumerate(("building", "planned", "proposed", "shipped"))}
TITLE_MAX = 120
DESCRIPTION_MAX = 2000


@dataclass(frozen=True)
class RoadmapRow:
    id: str
    title: str
    description: str | None
    status: str
    created_at: datetime


@dataclass(frozen=True)
class RoadmapItem:
    id: str
    title: str
    description: str | None
    status: str
    up: int
    down: int
    score: int
    my_vote: int  # -1, 0 or 1
    created_at: datetime


class RoadmapRepository(Protocol):
    async def items(self, scope: Scope) -> list[RoadmapRow]: ...

    async def get(self, scope: Scope, item_id: str) -> RoadmapRow | None: ...

    async def votes(self, item_ids: list[str]) -> dict[str, dict[str, int]]:
        """item id -> {user id: vote}."""
        ...

    async def set_vote(self, item_id: str, user_id: str, vote: int) -> None:
        """Upsert; 0 deletes the vote."""
        ...

    async def create(
        self, scope: Scope, *, title: str, description: str | None, by: str, at: datetime
    ) -> str: ...

    async def set_status(self, scope: Scope, item_id: str, status: str) -> None: ...


def _sort_key(item: RoadmapItem) -> tuple[int, int, float]:
    return (
        _STATUS_ORDER.get(item.status, len(_STATUS_ORDER)),
        -item.score,
        -item.created_at.timestamp(),
    )


class RoadmapService:
    def __init__(self, repo: RoadmapRepository, clock: Clock, audit: AuditLog) -> None:
        self.repo = repo
        self.clock = clock
        self.audit = audit

    async def list(self, scope: Scope, user: Principal) -> list[RoadmapItem]:
        rows = await self.repo.items(scope)
        votes = await self.repo.votes([r.id for r in rows])
        out: list[RoadmapItem] = []
        for r in rows:
            by_user = votes.get(r.id, {})
            up = sum(1 for v in by_user.values() if v > 0)
            down = sum(1 for v in by_user.values() if v < 0)
            out.append(
                RoadmapItem(
                    id=r.id,
                    title=r.title,
                    description=r.description,
                    status=r.status,
                    up=up,
                    down=down,
                    score=up - down,
                    my_vote=by_user.get(user.id, 0),
                    created_at=r.created_at,
                )
            )
        return sorted(out, key=_sort_key)

    async def vote(self, scope: Scope, user: Principal, item_id: str, vote: int) -> None:
        if vote not in (-1, 0, 1):
            raise ValidationFailed(
                "Vote up (1), down (-1) or take it back (0)", key="stax.error.roadmap_vote_invalid"
            )
        if await self.repo.get(scope, item_id) is None:
            raise NotFound("Roadmap item not found", key="stax.error.roadmap_item_not_found")
        await self.repo.set_vote(item_id, user.id, vote)

    async def propose(
        self, scope: Scope, user: Principal, title: str, description: str | None
    ) -> str:
        t = (title or "").strip()
        if not t:
            raise ValidationFailed("Title is required", key="stax.error.title_required")
        if len(t) > TITLE_MAX:
            raise ValidationFailed("Title is too long", key="stax.error.title_too_long")
        d = (description or "").strip()
        if len(d) > DESCRIPTION_MAX:
            raise ValidationFailed("Description is too long", key="stax.error.description_too_long")
        item_id = await self.repo.create(
            scope, title=t, description=d or None, by=user.id, at=self.clock.now()
        )
        await self.audit.record(scope, "roadmap.proposed", "roadmap_item", item_id, {"title": t})
        return item_id

    async def set_status(self, scope: Scope, user: Principal, item_id: str, status: str) -> None:
        if not user.is_admin:
            raise AdminRequired("Only an admin can do that", key="stax.error.admin_only")
        if status not in ROADMAP_STATUSES:
            raise ValidationFailed("Invalid status", key="stax.error.status_invalid")
        if await self.repo.get(scope, item_id) is None:
            raise NotFound("Roadmap item not found", key="stax.error.roadmap_item_not_found")
        await self.repo.set_status(scope, item_id, status)
        await self.audit.record(
            scope, "roadmap.status_changed", "roadmap_item", item_id, {"status": status}
        )
