"""The Pool: an open job board people request batches from.

Ported from ``lib/pool.ts`` and ``pool/actions.ts``. Pool tasks are kind
"pool" master-list tasks the admin flagged as up for grabs. Anyone signed in
may browse and send one claim (up to 10 jobs) at a time. Jobs named by a
PENDING claim are "held": off the board until the admin approves (which
assigns the still-available ones to the claimer) or declines.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final, Protocol

from .clock import Clock
from .crew import AssignRequest, CrewService, plural
from .errors import AdminRequired, Conflict, Forbidden, NotFound, StaxError, ValidationFailed
from .models import Principal, Scope
from .ports import AuditLog, Notifier
from .rules import format_cents
from .task_view import TaskView

MAX_CLAIM_TASKS: Final = 10
MAX_CLAIM_TEXT: Final = 500
MESSAGE_PREVIEW: Final = 60


@dataclass(frozen=True)
class ClaimTask:
    id: str
    title: str
    value_cents: int | None


@dataclass(frozen=True)
class ClaimRecord:
    id: str
    claimer_user_id: str
    task_ids: list[str]
    message: str | None
    status: str


@dataclass(frozen=True)
class ClaimView:
    id: str
    claimer_user_id: str
    claimer_name: str | None
    message: str | None
    status: str
    response_message: str | None
    created_at: datetime
    tasks: list[ClaimTask]
    total_cents: int


class PoolRepository(Protocol):
    async def pool_views(self, scope: Scope) -> list[TaskView]:
        """Kind pool, backlog, unassigned, not deleted; due date (none last), then
        value (highest first, none last), then newest."""
        ...

    async def claimable(self, scope: Scope, task_ids: Sequence[str]) -> list[ClaimTask]:
        """Of these ids, the ones on the board right now (holds aside)."""
        ...

    async def held_task_ids(self, scope: Scope) -> set[str]: ...

    async def has_pending_claim(self, scope: Scope, user_id: str) -> bool: ...

    async def insert_claim(
        self, scope: Scope, claimer_id: str, task_ids: list[str], message: str | None, at: datetime
    ) -> str: ...

    async def get_claim(self, scope: Scope, claim_id: str) -> ClaimRecord | None: ...

    async def update_claim(self, scope: Scope, claim_id: str, **values: Any) -> None: ...

    async def claim_views(
        self, scope: Scope, *, claimer_id: str | None = None, status: str | None = None
    ) -> list[ClaimView]:
        """A claimer's claims newest first, or claims in a status oldest first."""
        ...

    async def admin_ids(self) -> list[str]:
        """Active admins (the people who answer claims)."""
        ...


def _clean_text(value: str | None, too_long: str, *, key: str) -> str | None:
    text = (value or "").strip()
    if len(text) > MAX_CLAIM_TEXT:
        raise ValidationFailed(too_long, key=key)
    return text or None


@dataclass
class PoolService:
    repo: PoolRepository
    crew: CrewService
    clock: Clock
    audit: AuditLog
    notifier: Notifier

    async def board(self, scope: Scope) -> list[TaskView]:
        held = await self.repo.held_task_ids(scope)
        return [t for t in await self.repo.pool_views(scope) if t.id not in held]

    async def held(self, scope: Scope) -> set[str]:
        return await self.repo.held_task_ids(scope)

    async def my_claims(self, scope: Scope, user: Principal) -> list[ClaimView]:
        return await self.repo.claim_views(scope, claimer_id=user.id)

    async def pending_claims(self, scope: Scope, user: Principal) -> list[ClaimView]:
        if not user.is_admin:
            raise AdminRequired("Only an admin can do that", key="stax.error.admin_only")
        return await self.repo.claim_views(scope, status="pending")

    async def claim(
        self, scope: Scope, user: Principal, task_ids: Sequence[str], message: str | None = None
    ) -> str:
        if not task_ids:
            raise ValidationFailed("Pick at least one job", key="stax.error.jobs_pick_one")
        if len(task_ids) > MAX_CLAIM_TASKS:
            raise ValidationFailed("Max 10 jobs per request", key="stax.error.pool_too_many")
        if any(not i for i in task_ids):
            raise ValidationFailed("Invalid input", key="stax.error.input_invalid")
        note = _clean_text(
            message, "Keep the note under 500 characters", key="stax.error.note_under_500"
        )
        ids = list(dict.fromkeys(task_ids))

        if await self.repo.has_pending_claim(scope, user.id):
            raise Conflict(
                "You already have a pending request", key="stax.error.pool_pending_exists"
            )
        rows = await self.repo.claimable(scope, ids)
        if len(rows) != len(ids):
            raise Conflict(
                "Some of those jobs aren't available anymore — refresh and try again",
                key="stax.error.pool_jobs_gone",
            )
        held = await self.repo.held_task_ids(scope)
        if any(i in held for i in ids):
            raise Conflict(
                "Someone else already requested one of those jobs — refresh and try again",
                key="stax.error.pool_claim_taken",
            )

        claim_id = await self.repo.insert_claim(scope, user.id, ids, note, self.clock.now())
        total = sum(r.value_cents or 0 for r in rows)
        await self.audit.record(
            scope, "pool.claimed", "pool_claim", claim_id, {"taskIds": ids, "totalCents": total}
        )

        name = user.name or "Someone"
        n = len(ids)
        value_part = format_cents(total) if total > 0 else f"{n} job{plural(n)}"
        preview = f"{note[:MESSAGE_PREVIEW]}…" if note and len(note) > MESSAGE_PREVIEW else note
        for owner_id in await self.repo.admin_ids():
            if owner_id == user.id:
                continue
            await self.notifier.notify(
                scope,
                owner_id,
                title=f"🙋 {name} wants {n} job{plural(n)}",
                body=f'{value_part} — "{preview}"' if preview else value_part,
                url="/pool",
            )
        return claim_id

    async def _pending(self, scope: Scope, claim_id: str) -> ClaimRecord:
        if not claim_id:
            raise ValidationFailed("Missing id", key="stax.error.missing_id")
        claim = await self.repo.get_claim(scope, claim_id)
        if claim is None:
            raise NotFound("Request not found", key="stax.error.request_not_found")
        return claim

    async def cancel(self, scope: Scope, user: Principal, claim_id: str) -> None:
        claim = await self._pending(scope, claim_id)
        if claim.claimer_user_id != user.id:
            raise Forbidden("Not your request", key="stax.error.not_your_request")
        if claim.status != "pending":
            raise Conflict("Request already resolved", key="stax.error.request_already_resolved")
        await self.repo.update_claim(scope, claim.id, status="cancelled")
        await self.audit.record(
            scope, "pool.cancelled", "pool_claim", claim.id, {"taskIds": claim.task_ids}
        )

    async def approve(self, scope: Scope, admin: Principal, claim_id: str) -> None:
        """Assign every job that is still available; note the ones that weren't."""
        if not admin.is_admin:
            raise AdminRequired("Only an admin can do that", key="stax.error.admin_only")
        claim = await self._pending(scope, claim_id)
        if claim.status != "pending":
            raise Conflict("Request already resolved", key="stax.error.request_already_resolved")

        available = await self.repo.claimable(scope, claim.task_ids)
        available_ids = {r.id for r in available}
        skipped = [i for i in claim.task_ids if i not in available_ids]
        if not available:
            raise Conflict(
                "None of those jobs are still available — decline the request instead",
                key="stax.error.pool_none_available",
            )

        assigned: list[str] = []
        failed: list[str] = []
        for row in available:
            try:
                await self.crew.assign(
                    scope, admin, AssignRequest(task_id=row.id, user_id=claim.claimer_user_id)
                )
                assigned.append(row.id)
            except StaxError:
                failed.append(row.id)
        if not assigned:
            raise Conflict(
                "Could not assign those jobs — try again", key="stax.error.pool_assign_failed"
            )

        notes: list[str] = []
        if skipped:
            notes.append(f"{len(skipped)} job{plural(len(skipped))} no longer available")
        if failed:
            notes.append(f"{len(failed)} job{plural(len(failed))} couldn't be assigned")
        response = (
            f"Approved {len(assigned)} of {len(claim.task_ids)} — {'; '.join(notes)}"
            if notes
            else None
        )
        await self.repo.update_claim(
            scope,
            claim.id,
            status="approved",
            response_message=response,
            responded_at=self.clock.now(),
        )
        meta: dict[str, Any] = {
            "claimerUserId": claim.claimer_user_id,
            "assignedTaskIds": assigned,
        }
        if skipped:
            meta["skippedTaskIds"] = skipped
        if failed:
            meta["failedTaskIds"] = failed
        await self.audit.record(scope, "pool.approved", "pool_claim", claim.id, meta)
        n = len(assigned)
        await self.notifier.notify(
            scope,
            claim.claimer_user_id,
            title=f"✅ You got {n} job{plural(n)}",
            body="Check your Jobs list",
            url="/jobs",
        )

    async def decline(
        self, scope: Scope, admin: Principal, claim_id: str, reply: str | None = None
    ) -> None:
        if not admin.is_admin:
            raise AdminRequired("Only an admin can do that", key="stax.error.admin_only")
        response = _clean_text(
            reply, "Keep the reply under 500 characters", key="stax.error.reply_under_500"
        )
        claim = await self._pending(scope, claim_id)
        if claim.status != "pending":
            raise Conflict("Request already resolved", key="stax.error.request_already_resolved")
        await self.repo.update_claim(
            scope,
            claim.id,
            status="declined",
            response_message=response,
            responded_at=self.clock.now(),
        )
        meta: dict[str, Any] = {"claimerUserId": claim.claimer_user_id}
        if response:
            meta["responseMessage"] = response
        await self.audit.record(scope, "pool.declined", "pool_claim", claim.id, meta)
        await self.notifier.notify(
            scope,
            claim.claimer_user_id,
            title="Not this time",
            body=response or "Try again another day",
            url="/pool",
        )
