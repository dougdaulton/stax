"""The task as every screen shows it (the old ``TaskDTO``), with its computed fields.

Urgency, quadrant and score used to be computed in the browser; now the API
sends them, so all the rules live in ``domain/rules.py``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

from .rules import (
    Quadrant,
    Urgency,
    as_recurrence,
    as_task_color,
    compute_quadrant,
    compute_urgency,
    task_score,
)


@dataclass(frozen=True)
class Tag:
    id: str
    name: str
    color: str


@dataclass
class TaskView:
    id: str
    list_id: str
    title: str
    notes: str | None
    kind: str
    category: str | None
    color: str | None
    priority: str
    status: str
    value_cents: int | None
    due_date: date | None
    recurrence_rule: str | None
    days_of_week: list[int] | None
    urgent: bool
    prioritization_model: str
    delay_consequence: str | None
    quieted_on: date | None
    project_id: str | None
    source_task_id: str | None
    series_id: str | None
    assigned_to_user_id: str | None
    assigned_team_id: str | None
    assignee_name: str | None
    photo_required: bool
    completed_at: datetime | None
    created_at: datetime
    tags: list[Tag] = field(default_factory=list)
    score: int = 0
    urgency: Urgency | None = None
    quadrant: Quadrant | None = None


def build_task_view(
    row: object,
    *,
    tags: list[Tag],
    assignee_name: str | None,
    now: datetime,
    today: date,
) -> TaskView:
    """``row`` is anything with the task columns as attributes (an ORM row, a fake)."""
    r = row
    created = r.created_at  # type: ignore[attr-defined]
    if created.tzinfo is None:
        created = created.replace(tzinfo=now.tzinfo)
    completed = r.completed_at  # type: ignore[attr-defined]
    if completed is not None and completed.tzinfo is None:
        completed = completed.replace(tzinfo=now.tzinfo)
    urgency = compute_urgency(r.due_date, r.status, r.quieted_on, today)  # type: ignore[attr-defined]
    return TaskView(
        id=r.id,  # type: ignore[attr-defined]
        list_id=r.list_id,  # type: ignore[attr-defined]
        title=r.title,  # type: ignore[attr-defined]
        notes=r.notes,  # type: ignore[attr-defined]
        kind=r.kind,  # type: ignore[attr-defined]
        category=r.category,  # type: ignore[attr-defined]
        color=as_task_color(r.color),  # type: ignore[attr-defined]
        priority=r.priority,  # type: ignore[attr-defined]
        status=r.status,  # type: ignore[attr-defined]
        value_cents=r.value_cents,  # type: ignore[attr-defined]
        due_date=r.due_date,  # type: ignore[attr-defined]
        recurrence_rule=as_recurrence(r.recurrence_rule),  # type: ignore[attr-defined]
        days_of_week=r.days_of_week,  # type: ignore[attr-defined]
        urgent=r.urgent,  # type: ignore[attr-defined]
        prioritization_model=r.prioritization_model,  # type: ignore[attr-defined]
        delay_consequence=r.delay_consequence,  # type: ignore[attr-defined]
        quieted_on=r.quieted_on,  # type: ignore[attr-defined]
        project_id=r.project_id,  # type: ignore[attr-defined]
        source_task_id=r.source_task_id,  # type: ignore[attr-defined]
        series_id=r.series_id,  # type: ignore[attr-defined]
        assigned_to_user_id=r.assigned_to_user_id,  # type: ignore[attr-defined]
        assigned_team_id=r.assigned_team_id,  # type: ignore[attr-defined]
        assignee_name=assignee_name,
        photo_required=r.photo_required,  # type: ignore[attr-defined]
        completed_at=completed,
        created_at=created,
        tags=tags,
        score=task_score(r.priority, r.due_date, created, now),  # type: ignore[attr-defined]
        urgency=urgency,
        quadrant=compute_quadrant(
            r.prioritization_model,
            r.priority,
            r.urgent,
            urgency.tier,  # type: ignore[attr-defined]
        ),
    )
