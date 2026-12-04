"""The task on the wire (the screens' ``TaskDTO``), shared by every router that returns tasks."""

from __future__ import annotations

from datetime import date

from ..domain.task_view import TaskView
from .schemas import ApiModel, Timestamp


class TagOut(ApiModel):
    id: str
    name: str
    color: str


class UrgencyOut(ApiModel):
    tier: str
    is_quieted_today: bool
    days_late: int


class TaskOut(ApiModel):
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
    completed_at: Timestamp | None
    created_at: Timestamp
    tags: list[TagOut]
    score: int
    urgency: UrgencyOut
    quadrant: str


def task_out(v: TaskView) -> TaskOut:
    return TaskOut.model_validate(v)
