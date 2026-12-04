"""The roadmap and its votes on SQLAlchemy."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.models import Scope
from ...domain.roadmap import RoadmapRow
from .base import scoped
from .tables import RoadmapItemRow, RoadmapVoteRow


def _row(r: RoadmapItemRow) -> RoadmapRow:
    return RoadmapRow(
        id=r.id, title=r.title, description=r.description, status=r.status, created_at=r.created_at
    )


class SqlRoadmapRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def items(self, scope: Scope) -> list[RoadmapRow]:
        stmt = scoped(select(RoadmapItemRow), RoadmapItemRow, scope)
        return [_row(r) for r in (await self.s.execute(stmt)).scalars()]

    async def get(self, scope: Scope, item_id: str) -> RoadmapRow | None:
        stmt = scoped(
            select(RoadmapItemRow).where(RoadmapItemRow.id == item_id), RoadmapItemRow, scope
        )
        row = (await self.s.execute(stmt)).scalar()
        return _row(row) if row else None

    async def votes(self, item_ids: list[str]) -> dict[str, dict[str, int]]:
        out: dict[str, dict[str, int]] = {}
        if not item_ids:
            return out
        rows = await self.s.execute(
            select(RoadmapVoteRow).where(RoadmapVoteRow.roadmap_item_id.in_(item_ids))
        )
        for v in rows.scalars():
            out.setdefault(v.roadmap_item_id, {})[v.user_id] = v.vote
        return out

    async def set_vote(self, item_id: str, user_id: str, vote: int) -> None:
        existing = await self.s.get(RoadmapVoteRow, (item_id, user_id))
        if vote == 0:
            if existing is not None:
                await self.s.delete(existing)
        elif existing is None:
            self.s.add(RoadmapVoteRow(roadmap_item_id=item_id, user_id=user_id, vote=vote))
        else:
            existing.vote = vote
        await self.s.flush()

    async def create(
        self, scope: Scope, *, title: str, description: str | None, by: str, at: datetime
    ) -> str:
        row = RoadmapItemRow(
            title=title,
            description=description,
            created_by=by,
            created_at=at,
            tenant_id=scope.tenant_id,
            persona_id=scope.persona_id,
        )
        self.s.add(row)
        await self.s.flush()
        return row.id

    async def set_status(self, scope: Scope, item_id: str, status: str) -> None:
        await self.s.execute(
            update(RoadmapItemRow)
            .where(
                RoadmapItemRow.id == item_id,
                RoadmapItemRow.tenant_id == scope.tenant_id,
                RoadmapItemRow.persona_id == scope.persona_id,
            )
            .values(status=status)
        )
