"""The AI task assistant: chats that draft tasks, and committing an approved draft.

Ported from the Next.js app's ``lib/ai.ts``, ``lib/ai-queries.ts`` and
``app/(app)/assistant/actions.ts``. The chat is propose-then-commit:

- ``send`` stores the user's turn, runs ONE model turn, and stores the reply.
  When the model has tasks to suggest it calls the ``propose_task_list`` tool;
  that input is normalised into a draft batch (``ProposedTask``) and stored on
  the reply. Nothing else is written.
- ``commit`` turns an approved batch (the stored one, or the one the screen
  edited) into real tasks, once. Every task is validated again here, because
  the screen may have edited the batch and the model's ids are only hints.

Who may use it: admins and captains (the API's ``AssistantUser``), and only
when an Anthropic key is configured. Behaviour is role-aware:

- admin   -> tasks land on the admin's master list (chores on the Family list)
             and are handed out through the crew service's linked-copy flow
             when an assignee was resolved.
- captain -> tasks go to a teammate, one of their teams, or themselves. Never
             the master list and never anyone outside their teams; this is
             re-checked against their placements at commit, not trusted from
             the draft.

Pure: storage, the model, task writes, people and assignment are ports or
services passed in.
"""

from __future__ import annotations

import logging
import math
import re
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal, Protocol

from .clock import Clock
from .crew import AssignRequest, CrewService
from .emails import first_name
from .errors import Conflict, Forbidden, NotFound, StaxError, ValidationFailed
from .models import Principal, Scope
from .people import AssigneeOptions, PeopleService
from .ports import AuditLog
from .rules import PRIORITIES, RECURRENCE_RULES, TASK_KINDS
from .tasks import NewTask, TaskRepository, clean_tag_names

log = logging.getLogger("stax.assistant")

DEFAULT_TITLE = "New chat"
TITLE_MAX = 120
AUTO_TITLE_MAX = 60
MESSAGE_MAX = 10_000
COMMIT_MAX = 100
TAG_CAP = 25
# Generous cap so a long list's tool call can't get truncated mid-JSON (which
# would drop the whole proposal). Big batches need room.
MAX_TOKENS = 8192
TOOL_NAME = "propose_task_list"

NOT_SET_UP = "The assistant isn't set up yet"
CHAT_NOT_FOUND = "Chat not found"
PROPOSAL_NOT_FOUND = "Proposal not found"

Mode = Literal["admin", "captain"]
Role = Literal["user", "assistant"]

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SPACES = re.compile(r"\s+")


class AssistantNotConfigured(StaxError):
    """No usable Anthropic key (none set, or a saved one that no longer decrypts)."""

    slug = "not_configured"
    status = 503


# ---------------------------------------------------------------- records


@dataclass(frozen=True)
class ProposedTask:
    """A DRAFT task: nothing is written until it is committed.

    Stored on the assistant message as the camelCase JSON the screens read
    (``to_json``), the same shape the old app stored.
    """

    title: str
    notes: str | None = None
    category: str | None = None
    priority: str = "p2"
    value_cents: int | None = None
    due_date: str | None = None
    recurrence: str | None = None
    kind: str = "work"
    tags: list[str] = field(default_factory=list)
    assignee_user_id: str | None = None
    assignee_team_id: str | None = None
    assignee_name: str | None = None

    def to_json(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "notes": self.notes,
            "category": self.category,
            "priority": self.priority,
            "valueCents": self.value_cents,
            "dueDate": self.due_date,
            "recurrence": self.recurrence,
            "kind": self.kind,
            "tags": list(self.tags),
            "assigneeUserId": self.assignee_user_id,
            "assigneeTeamId": self.assignee_team_id,
            "assigneeName": self.assignee_name,
        }


@dataclass(frozen=True)
class Conversation:
    id: str
    owner_user_id: str
    title: str
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class Message:
    id: str
    conversation_id: str
    role: Role
    content: str
    proposal: list[dict[str, Any]] | None
    committed_at: datetime | None
    created_at: datetime


@dataclass(frozen=True)
class ChatTurn:
    role: Role
    content: str


@dataclass(frozen=True)
class ToolCall:
    name: str
    input: Any


@dataclass(frozen=True)
class ModelReply:
    """One model turn: its text blocks joined, and any tool calls it made."""

    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)


@dataclass(frozen=True)
class SentTurn:
    user_message: Message
    assistant_message: Message


@dataclass(frozen=True)
class CommitResult:
    created: int
    assigned: int


@dataclass(frozen=True)
class AssigneeContext:
    """Who the model may place work with (ids it must copy exactly)."""

    users: list[tuple[str, str | None]]  # (id, name)
    teams: list[tuple[str, str]]  # (id, name)

    @classmethod
    def from_options(cls, opts: AssigneeOptions) -> AssigneeContext:
        return cls(
            users=[(u.id, u.name) for u in opts.users],
            teams=[(t.id, t.name) for t in opts.teams],
        )


# ---------------------------------------------------------------- ports


class AssistantModel(Protocol):
    """The language model behind the chat (Anthropic in production, a fake in tests)."""

    async def configured(self) -> bool:
        """Whether a key is available. False means every assistant call is refused."""
        ...

    async def respond(
        self,
        *,
        system: str,
        tools: Sequence[Mapping[str, Any]],
        messages: Sequence[ChatTurn],
        max_tokens: int,
    ) -> ModelReply:
        """Run one turn. Raises ``AssistantNotConfigured`` or ``UpstreamError``."""
        ...


class AssistantRepository(Protocol):
    """Conversations and messages, always the owner's and the scope's."""

    async def list_conversations(
        self, scope: Scope, owner_id: str, *, archived: bool
    ) -> list[Conversation]:
        """Active ones newest-updated first; archived ones most-recently-archived first."""
        ...

    async def get_conversation(self, scope: Scope, conversation_id: str) -> Conversation | None: ...

    async def insert_conversation(
        self, scope: Scope, owner_id: str, title: str, at: datetime
    ) -> Conversation: ...

    async def update_conversation(
        self, scope: Scope, conversation_id: str, **values: Any
    ) -> Conversation: ...

    async def delete_conversation(self, scope: Scope, conversation_id: str) -> None:
        """The conversation and its messages."""
        ...

    async def messages(self, conversation_id: str) -> list[Message]:
        """Oldest first."""
        ...

    async def insert_message(
        self,
        conversation_id: str,
        role: Role,
        content: str,
        proposal: list[dict[str, Any]] | None,
        at: datetime,
    ) -> Message: ...

    async def get_message(self, scope: Scope, message_id: str) -> tuple[Message, str] | None:
        """The message and its conversation's owner id, when the conversation is in scope."""
        ...

    async def claim_commit(self, message_id: str, at: datetime) -> bool:
        """Set ``committed_at`` only if it is still empty; False if someone got there first."""
        ...

    async def keep(self) -> None:
        """Make what's written so far durable before the slow model call.

        The user's turn then survives a model failure (as before), and the
        database isn't held in a write transaction while the model thinks.
        """
        ...

    async def ensure_team_list(self, scope: Scope, team_id: str, team_name: str) -> str: ...

    async def set_assignee(
        self, scope: Scope, task_id: str, user_id: str | None, team_id: str | None
    ) -> None:
        """Direct placement for a captain's task (no linked copy)."""
        ...


# ---------------------------------------------------------------- prompts and tool


def _people_lines(ctx: AssigneeContext, empty: str) -> str:
    if not ctx.users:
        return empty
    return "\n".join(f"- {name or '(unnamed)'} — id: {uid}" for uid, name in ctx.users)


def _team_lines(ctx: AssigneeContext, empty: str) -> str:
    if not ctx.teams:
        return empty
    return "\n".join(f"- {name} — id: {tid}" for tid, name in ctx.teams)


def owner_label(name: str | None) -> str:
    """How the admin prompt names the owner: their first name, or "the owner"."""
    first = first_name(name)
    return "the owner" if first == "Someone" else first


def captain_system_prompt(ctx: AssigneeContext, today_iso: str) -> str:
    people = _people_lines(ctx, "(no teammates yet)")
    teams = _team_lines(ctx, "(you're not on any teams)")
    rules = " | ".join(RECURRENCE_RULES)
    return f"""You are the task assistant inside Stax, a household task manager.
You're helping a CAPTAIN — they direct the work for the teams they're on (they
are not a system admin). They paste lists or talk it through; you turn that into
clean tasks for their teams. Today is {today_iso}.

How you work:
- If the message contains anything that can become tasks — a list, or even a
  single actionable item — you MUST call the propose_task_list tool IN THIS SAME
  TURN with the full current batch (re-send the complete batch each revision).
  Don't describe the tasks in prose instead of calling the tool.
- Keep any chat text to one short sentence. Make sensible assumptions and note
  them briefly. The captain reviews and commits it themselves — you never save tasks.

Task fields: title (short imperative), notes (or null), priority (p1|p2|p3,
default p2), valueCents (integer cents or null), dueDate (YYYY-MM-DD vs today,
or null), recurrence ({rules} or null), tags (lowercase,
or []), category (or null). Use kind "work" for everything.

Placement — IMPORTANT:
- To put a task on the captain's OWN job list, leave assigneeUserId and
  assigneeTeamId BOTH null.
- To assign it to a specific teammate, set assigneeUserId to that person's id.
- To give it to a whole team, set assigneeTeamId to that team's id.
- Copy ids EXACTLY from the lists below. Never invent ids. The captain can only
  direct people on their own teams and those teams — never anyone else, and they
  cannot see or change the admin's master list.

Teammates the captain can assign to:
{people}

Teams the captain can assign to:
{teams}"""


def admin_system_prompt(owner: str, ctx: AssigneeContext, today_iso: str) -> str:
    """The admin's prompt. ``owner`` is the admin's first name (never hard-coded)."""
    people = _people_lines(ctx, "(no workers yet)")
    teams = _team_lines(ctx, "(no teams yet)")
    rules = " | ".join(RECURRENCE_RULES)
    # "the owner" reads as a name in the sentences below, except at the start of one.
    # Pronouns stay "their"/"them": a name never says which one a person uses.
    lead = owner[0].upper() + owner[1:]
    return f"""You are the task assistant inside Stax, a household task manager owned by {owner}.
{lead} pastes raw lists or talks through what needs doing; you turn that into clean,
structured tasks for their master list. Today is {today_iso}.

How you work:
- If the message contains anything that can become tasks — a list, or even a
  single actionable item — you MUST call the propose_task_list tool IN THIS SAME
  TURN with the full current batch. Don't describe the tasks in prose instead of
  calling the tool. Re-send the COMPLETE batch each time you revise it (the UI
  shows the latest tool call as an editable draft).
- Keep any chat text to one short sentence — the tool call is what matters, and
  long preambles waste space. Only ask a clarifying question when it genuinely
  changes the tasks; otherwise make sensible assumptions and note them briefly.
- {lead} reviews and commits the draft themselves — you never "save" tasks. After
  proposing, tell them to review and hit Commit, or to tell you what to change.

Task fields:
- title: short imperative ("Clean the gutters"). Strip list bullets/numbering.
- notes: optional extra detail/instructions, else null.
- kind: one of chore | opportunity | work | project | pool. Default "work".
  Use "chore" for recurring family duties (these go to the family circle).
- priority: p1 (urgent) | p2 (normal, default) | p3 (low).
- valueCents: dollar value as INTEGER CENTS ($40 -> 4000), else null.
- dueDate: YYYY-MM-DD resolved against today, else null.
- recurrence: {rules} or null.
- tags: lowercase short labels, else [].
- Assignment: only set an assignee when {owner} clearly indicates one ("give the
  gutters to Jake"). Put the person's id in assigneeUserId OR a team's id in
  assigneeTeamId (never both), copied EXACTLY from the lists below; otherwise
  leave both null. Do not invent ids. Chores are family-wide; leave them
  unassigned. Also set assigneeName to the chosen person/team's display name.

Workers you can assign to:
{people}

Teams you can assign to:
{teams}"""


def propose_tool(owner: str) -> dict[str, Any]:
    """The ``propose_task_list`` tool schema (JSON Schema, as the old app sent it)."""
    return {
        "name": TOOL_NAME,
        "description": (
            f"Propose a batch of draft tasks for {owner} to review and commit. Always "
            "include the complete current batch, not just changes."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "tasks": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string"},
                            "notes": {"type": ["string", "null"]},
                            "category": {"type": ["string", "null"]},
                            "priority": {"type": "string", "enum": list(PRIORITIES)},
                            "valueCents": {"type": ["integer", "null"]},
                            "dueDate": {
                                "type": ["string", "null"],
                                "description": "YYYY-MM-DD or null",
                            },
                            "recurrence": {
                                "type": ["string", "null"],
                                "enum": [*RECURRENCE_RULES, None],
                            },
                            "kind": {"type": "string", "enum": list(TASK_KINDS)},
                            "tags": {"type": "array", "items": {"type": "string"}},
                            "assigneeUserId": {"type": ["string", "null"]},
                            "assigneeTeamId": {"type": ["string", "null"]},
                            "assigneeName": {"type": ["string", "null"]},
                        },
                        "required": ["title"],
                    },
                }
            },
            "required": ["tasks"],
        },
    }


# ---------------------------------------------------------------- normalisation


def _as_string(v: Any) -> str | None:
    return v.strip() if isinstance(v, str) and v.strip() else None


def _clamp(v: Any, allowed: Sequence[str], fallback: str) -> str:
    return v if isinstance(v, str) and v in allowed else fallback


def _round_half_up(x: float) -> int:
    """JavaScript's ``Math.round`` (half away toward +inf), not Python's banker's rounding."""
    return math.floor(x + 0.5)


def _valid_date(v: str | None) -> str | None:
    """``YYYY-MM-DD`` that is a real day, else None (a bad date would fail the insert later)."""
    if v is None or not _DATE_RE.match(v):
        return None
    try:
        date.fromisoformat(v)
    except ValueError:
        return None
    return v


def normalize_task(raw: Mapping[str, Any], ctx: AssigneeContext) -> ProposedTask | None:
    """Raw tool input -> a clean draft, or None when it has no title.

    The model's fields are hints: unknown enums fall back to defaults, ids are
    kept only when they are in ``ctx`` (else a name match is tried), chores are
    never assigned, and money is whole non-negative cents.
    """
    title = _as_string(raw.get("title"))
    if not title:
        return None

    rec = _as_string(raw.get("recurrence"))
    recurrence = rec if rec in RECURRENCE_RULES else None

    value_cents: int | None = None
    v = raw.get("valueCents")
    # bool is an int in Python; the model meaning "true" is not an amount.
    if isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v):
        value_cents = max(0, _round_half_up(v))

    due_date = _valid_date(_as_string(raw.get("dueDate")))

    tags: list[str] = []
    if isinstance(raw.get("tags"), list):
        cleaned = [t.strip().lower() if isinstance(t, str) else "" for t in raw["tags"]]
        tags = list(dict.fromkeys(t for t in cleaned if t))[:TAG_CAP]

    kind = _clamp(raw.get("kind"), TASK_KINDS, "work")
    user_id: str | None = None
    team_id: str | None = None
    name: str | None = None
    if kind != "chore":
        u_id = _as_string(raw.get("assigneeUserId"))
        t_id = _as_string(raw.get("assigneeTeamId"))
        hint = _as_string(raw.get("assigneeName"))
        user = next((u for u in ctx.users if u[0] == u_id), None) if u_id else None
        team = next((t for t in ctx.teams if t[0] == t_id), None) if t_id else None
        if user:
            user_id, name = user[0], user[1] or hint
        elif team:
            team_id, name = team
        elif hint:
            lc = hint.lower()
            user = next((u for u in ctx.users if (u[1] or "").lower() == lc), None)
            team = next((t for t in ctx.teams if t[1].lower() == lc), None)
            if user:
                user_id, name = user[0], user[1] or hint
            elif team:
                team_id, name = team

    category = _as_string(raw.get("category"))
    return ProposedTask(
        title=title[:300],
        notes=_as_string(raw.get("notes")),
        category=category.lower() if category else None,
        priority=_clamp(raw.get("priority"), PRIORITIES, "p2"),
        value_cents=value_cents,
        due_date=due_date,
        recurrence=recurrence,
        kind=kind,
        tags=tags,
        assignee_user_id=user_id,
        assignee_team_id=team_id,
        assignee_name=name,
    )


def proposal_from_reply(reply: ModelReply, ctx: AssigneeContext) -> list[ProposedTask] | None:
    """The batch from the reply's ``propose_task_list`` call(s); the last non-empty one wins."""
    proposal: list[ProposedTask] | None = None
    for call in reply.tool_calls:
        if call.name != TOOL_NAME or not isinstance(call.input, Mapping):
            continue
        items = call.input.get("tasks")
        if not isinstance(items, list):
            continue
        tasks = [
            t
            for t in (normalize_task(i, ctx) for i in items if isinstance(i, Mapping))
            if t is not None
        ]
        if tasks:
            proposal = tasks
    return proposal


def reply_text(text: str, proposal: Sequence[ProposedTask] | None) -> str:
    """The reply as shown, with the old fallbacks when the model only called the tool."""
    text = text.strip()
    if text:
        return text
    if proposal:
        n = len(proposal)
        noun = "task" if n == 1 else "tasks"
        return f"I've drafted {n} {noun} below — review and Commit, or tell me what to change."
    return "Tell me what tasks you'd like to add, or paste a list."


# ---------------------------------------------------------------- commit validation


_FIELD_INVALID = "stax.error.proposed_task.field_invalid"
_FIELD_TOO_LONG = "stax.error.proposed_task.field_too_long"


def _bad(
    i: int, what: str, *, key: str, params: Mapping[str, object] | None = None
) -> ValidationFailed:
    """Task ``i``'s problem; ``key``'s text starts "Task {n}: "."""
    return ValidationFailed(f"Task {i + 1}: {what}", key=key, params={"n": i + 1, **(params or {})})


def _opt_text(raw: Mapping[str, Any], key: str, i: int, max_len: int, *, trim: bool) -> str | None:
    v = raw.get(key)
    if v is None:
        return None
    if not isinstance(v, str):
        raise _bad(i, f"invalid {key}", key=_FIELD_INVALID, params={"field": key})
    out = v.strip() if trim else v
    if len(out) > max_len:
        raise _bad(i, f"{key} is too long", key=_FIELD_TOO_LONG, params={"field": key})
    return out


def _opt_id(raw: Mapping[str, Any], key: str, i: int) -> str | None:
    v = raw.get(key)
    if v is None:
        return None
    if not isinstance(v, str) or not v:
        raise _bad(i, f"invalid {key}", key=_FIELD_INVALID, params={"field": key})
    return v


def validate_proposal(source: Any) -> list[ProposedTask]:
    """The old ``proposalSchema``: every field checked, 1 to 100 tasks."""
    if not isinstance(source, list) or not source:
        raise ValidationFailed("Nothing to commit", key="stax.error.proposal_commit_empty")
    if len(source) > COMMIT_MAX:
        raise ValidationFailed(
            "Commits are capped at 100 tasks at a time", key="stax.error.proposal_commit_too_many"
        )
    out: list[ProposedTask] = []
    for i, raw in enumerate(source):
        if not isinstance(raw, Mapping):
            raise _bad(i, "invalid task", key="stax.error.proposed_task.invalid")
        title = raw.get("title")
        if not isinstance(title, str) or not title.strip():
            raise _bad(i, "a title is required", key="stax.error.proposed_task.title_required")
        if len(title.strip()) > 300:
            raise _bad(i, "the title is too long", key="stax.error.proposed_task.title_too_long")
        priority = raw.get("priority")
        if priority not in PRIORITIES:
            raise _bad(i, "invalid priority", key="stax.error.proposed_task.priority_invalid")
        kind = raw.get("kind")
        if kind not in TASK_KINDS:
            raise _bad(i, "invalid kind", key="stax.error.proposed_task.kind_invalid")
        value = raw.get("valueCents")
        if value is not None and (
            isinstance(value, bool)
            or not isinstance(value, int | float)
            or value != int(value)
            or not 0 <= value <= 100_000_000
        ):
            raise _bad(i, "invalid value", key="stax.error.proposed_task.value_invalid")
        due = raw.get("dueDate")
        if due is not None and (not isinstance(due, str) or _valid_date(due) is None):
            raise _bad(
                i, "due date must be YYYY-MM-DD", key="stax.error.proposed_task.due_date_format"
            )
        rec = raw.get("recurrence")
        if rec is not None and rec not in RECURRENCE_RULES:
            raise _bad(i, "invalid recurrence", key="stax.error.proposed_task.recurrence_invalid")
        tags = raw.get("tags", [])
        if not isinstance(tags, list) or len(tags) > TAG_CAP:
            raise _bad(
                i, "a task can have at most 25 tags", key="stax.error.proposed_task.too_many_tags"
            )
        clean_tags: list[str] = []
        for t in tags:
            if not isinstance(t, str) or not t.strip() or len(t.strip()) > 50:
                raise _bad(
                    i, "tags must be 1 to 50 characters", key="stax.error.proposed_task.tag_length"
                )
            clean_tags.append(t.strip())
        name = raw.get("assigneeName")
        if name is not None and not isinstance(name, str):
            raise _bad(i, "invalid assigneeName", key="stax.error.proposed_task.assignee_invalid")
        out.append(
            ProposedTask(
                title=title.strip(),
                notes=_opt_text(raw, "notes", i, 10_000, trim=False),
                category=_opt_text(raw, "category", i, 100, trim=True),
                priority=priority,
                value_cents=int(value) if value is not None else None,
                due_date=due,
                recurrence=rec,
                kind=kind,
                tags=clean_tags,
                assignee_user_id=_opt_id(raw, "assigneeUserId", i),
                assignee_team_id=_opt_id(raw, "assigneeTeamId", i),
                assignee_name=name,
            )
        )
    return out


def _aware(dt: datetime) -> datetime:
    # SQLite hands back naive datetimes; every stored time is UTC.
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


# ---------------------------------------------------------------- service


class AssistantService:
    def __init__(
        self,
        repo: AssistantRepository,
        model: AssistantModel,
        tasks: TaskRepository,
        people: PeopleService,
        crew: CrewService,
        clock: Clock,
        audit: AuditLog,
    ) -> None:
        self.repo = repo
        self.model = model
        self.tasks = tasks
        self.people = people
        self.crew = crew
        self.clock = clock
        self.audit = audit

    # ---- guards

    async def _ready(self, user: Principal) -> Mode:
        """Admins and captains only, and only with a key. Returns the prompt mode."""
        if not user.can_use_assistant:
            raise Forbidden(
                "The assistant is for admins and captains", key="stax.error.assistant_roles"
            )
        if not await self.model.configured():
            raise AssistantNotConfigured(NOT_SET_UP, key="stax.error.assistant_not_set_up")
        return "admin" if user.is_admin else "captain"

    async def _owned(self, scope: Scope, user: Principal, conversation_id: str) -> Conversation:
        """Another person's chat is absent, not forbidden."""
        if not conversation_id:
            raise ValidationFailed("Missing id", key="stax.error.missing_id")
        c = await self.repo.get_conversation(scope, conversation_id)
        if c is None or c.owner_user_id != user.id:
            raise NotFound(CHAT_NOT_FOUND, key="stax.error.chat_not_found")
        return c

    async def _placements(self, scope: Scope, user: Principal, mode: Mode) -> AssigneeOptions:
        if mode == "admin":
            return await self.people.assignees(user, scope)
        return await self.people.captain_placements(user, scope, user.id)

    def _after(self, prev: datetime | None) -> datetime:
        """Now, but strictly after ``prev``: a reply never sorts before the turn it answers,
        even when the clock is coarse (or fixed, in tests)."""
        now = self.clock.now()
        if prev is not None and now <= _aware(prev):
            return _aware(prev) + timedelta(microseconds=1)
        return now

    # ---- conversations

    async def conversations(self, scope: Scope, user: Principal) -> list[Conversation]:
        await self._ready(user)
        return await self.repo.list_conversations(scope, user.id, archived=False)

    async def archived(self, scope: Scope, user: Principal) -> list[Conversation]:
        await self._ready(user)
        return await self.repo.list_conversations(scope, user.id, archived=True)

    async def create(self, scope: Scope, user: Principal) -> Conversation:
        await self._ready(user)
        c = await self.repo.insert_conversation(scope, user.id, DEFAULT_TITLE, self.clock.now())
        await self.audit.record(scope, "ai.conversation_created", "ai_conversation", c.id)
        return c

    async def rename(self, scope: Scope, user: Principal, conversation_id: str, title: str) -> None:
        await self._ready(user)
        await self._owned(scope, user, conversation_id)
        clean = (title or "").strip()[:TITLE_MAX] or DEFAULT_TITLE
        await self.repo.update_conversation(
            scope, conversation_id, title=clean, updated_at=self.clock.now()
        )

    async def delete(self, scope: Scope, user: Principal, conversation_id: str) -> None:
        await self._ready(user)
        await self._owned(scope, user, conversation_id)
        await self.repo.delete_conversation(scope, conversation_id)
        await self.audit.record(
            scope, "ai.conversation_deleted", "ai_conversation", conversation_id
        )

    async def archive(self, scope: Scope, user: Principal, conversation_id: str) -> None:
        await self._ready(user)
        await self._owned(scope, user, conversation_id)
        await self.repo.update_conversation(scope, conversation_id, archived_at=self.clock.now())

    async def unarchive(self, scope: Scope, user: Principal, conversation_id: str) -> Conversation:
        await self._ready(user)
        await self._owned(scope, user, conversation_id)
        return await self.repo.update_conversation(
            scope, conversation_id, archived_at=None, updated_at=self.clock.now()
        )

    async def messages(self, scope: Scope, user: Principal, conversation_id: str) -> list[Message]:
        await self._ready(user)
        await self._owned(scope, user, conversation_id)
        return await self.repo.messages(conversation_id)

    # ---- chat

    async def send(
        self, scope: Scope, user: Principal, conversation_id: str, text: str
    ) -> SentTurn:
        mode = await self._ready(user)
        convo = await self._owned(scope, user, conversation_id)
        user_text = (text or "").strip()
        if not user_text:
            raise ValidationFailed("Type a message", key="stax.error.message_empty")
        if len(user_text) > MESSAGE_MAX:
            raise ValidationFailed("That message is too long", key="stax.error.message_too_long")

        history = await self.repo.messages(conversation_id)
        last = history[-1].created_at if history else None
        user_msg = await self.repo.insert_message(
            conversation_id, "user", user_text, None, self._after(last)
        )
        # Store the user's turn for good first, so it survives a model failure.
        await self.repo.keep()

        ctx = AssigneeContext.from_options(await self._placements(scope, user, mode))
        today = self.clock.today().isoformat()
        owner = owner_label(user.name)
        if mode == "admin":
            system = admin_system_prompt(owner, ctx, today)
        else:
            system = captain_system_prompt(ctx, today)
        turns = [ChatTurn(m.role, m.content) for m in [*history, user_msg]]
        reply = await self.model.respond(
            system=system, tools=[propose_tool(owner)], messages=turns, max_tokens=MAX_TOKENS
        )
        proposal = proposal_from_reply(reply, ctx)
        assistant_msg = await self.repo.insert_message(
            conversation_id,
            "assistant",
            reply_text(reply.text, proposal),
            [t.to_json() for t in proposal] if proposal else None,
            self._after(user_msg.created_at),
        )

        # Bump updatedAt; title the chat from the first user line if still default.
        changes: dict[str, Any] = {"updated_at": self.clock.now()}
        if convo.title == DEFAULT_TITLE:
            changes["title"] = _SPACES.sub(" ", user_text).strip()[:AUTO_TITLE_MAX]
        await self.repo.update_conversation(scope, conversation_id, **changes)
        return SentTurn(user_msg, assistant_msg)

    # ---- commit

    async def commit(
        self,
        scope: Scope,
        user: Principal,
        message_id: str,
        tasks_override: Sequence[Mapping[str, Any]] | None = None,
    ) -> CommitResult:
        mode = await self._ready(user)
        if not message_id:
            raise ValidationFailed("Missing id", key="stax.error.missing_id")
        found = await self.repo.get_message(scope, message_id)
        if found is None or found[1] != user.id:
            raise NotFound(PROPOSAL_NOT_FOUND, key="stax.error.proposal_not_found")
        msg = found[0]
        if msg.role != "assistant":
            raise ValidationFailed(
                "That message has no proposal", key="stax.error.proposal_missing"
            )
        if msg.committed_at is not None:
            raise Conflict("Already committed", key="stax.error.already_committed")

        # Prefer the (possibly edited) batch the screen sent; fall back to stored.
        source = tasks_override if tasks_override is not None else (msg.proposal or [])
        clean = validate_proposal(list(source))

        # Claim the message before writing anything: two quick clicks (or two tabs)
        # can't both create the batch; the loser gets "Already committed".
        if not await self.repo.claim_commit(message_id, self.clock.now()):
            raise Conflict("Already committed", key="stax.error.already_committed")

        tag_ids = await self.tasks.ensure_tags(
            scope, clean_tag_names([n for t in clean for n in t.tags])
        )
        if mode == "admin":
            created, assigned = await self._commit_admin(scope, user, clean, tag_ids)
        else:
            created, assigned = await self._commit_captain(scope, user, clean, tag_ids)

        await self.audit.record(
            scope,
            "ai.proposal_committed",
            "ai_message",
            message_id,
            {"created": created, "assigned": assigned, "mode": mode},
        )
        return CommitResult(created, assigned)

    async def _insert(
        self,
        scope: Scope,
        user: Principal,
        t: ProposedTask,
        *,
        list_id: str,
        kind: str,
        status: str,
        tag_ids: Mapping[str, str],
    ) -> str:
        # A recurring task is its own series id from the start (as TaskService.create does).
        task_id = str(uuid.uuid4())
        await self.tasks.insert(
            scope,
            NewTask(
                id=task_id,
                list_id=list_id,
                title=t.title,
                created_by=user.id,
                status=status,
                notes=t.notes,
                kind=kind,
                category=t.category,
                priority=t.priority,
                value_cents=t.value_cents,
                due_date=date.fromisoformat(t.due_date) if t.due_date else None,
                recurrence_rule=t.recurrence,
                series_id=task_id if t.recurrence else None,
            ),
        )
        wanted = [tag_ids[n] for n in clean_tag_names(t.tags) if n in tag_ids]
        if wanted:
            await self.tasks.link_tags(task_id, wanted)
        return task_id

    async def _commit_admin(
        self,
        scope: Scope,
        user: Principal,
        clean: Sequence[ProposedTask],
        tag_ids: Mapping[str, str],
    ) -> tuple[int, int]:
        """Master list (chores on the Family list); assignees get the linked-copy flow."""
        master = await self.tasks.ensure_master_list(scope, user.id)
        family = (
            await self.tasks.ensure_family_list(scope)
            if any(t.kind == "chore" for t in clean)
            else None
        )
        created = assigned = 0
        for t in clean:
            list_id = family if t.kind == "chore" and family else master
            task_id = await self._insert(
                scope, user, t, list_id=list_id, kind=t.kind, status="backlog", tag_ids=tag_ids
            )
            created += 1
            if t.kind != "chore" and (t.assignee_user_id or t.assignee_team_id):
                # One of the two, as the crew rules require; a stale or bad id only
                # skips the assignment, the task itself stays (as before).
                req = AssignRequest(
                    task_id=task_id,
                    user_id=t.assignee_user_id,
                    team_id=None if t.assignee_user_id else t.assignee_team_id,
                )
                try:
                    await self.crew.assign(scope, user, req)
                    assigned += 1
                except StaxError as exc:
                    log.warning("assistant auto-assign skipped: %s", exc)
        return created, assigned

    async def _commit_captain(
        self,
        scope: Scope,
        user: Principal,
        clean: Sequence[ProposedTask],
        tag_ids: Mapping[str, str],
    ) -> tuple[int, int]:
        """A teammate, one of their teams, or themselves; checked against their placements now."""
        placements = await self.people.captain_placements(user, scope, user.id)
        allowed_users = {u.id for u in placements.users}
        team_names = {t.id: t.name for t in placements.teams}
        team_lists: dict[str, str] = {}
        personal_lists: dict[str, str] = {}
        created = assigned = 0
        for t in clean:
            to_user: str | None = None
            to_team: str | None = None
            if t.assignee_team_id and t.assignee_team_id in team_names:
                to_team = t.assignee_team_id
                if to_team not in team_lists:
                    team_lists[to_team] = await self.repo.ensure_team_list(
                        scope, to_team, team_names[to_team]
                    )
                list_id = team_lists[to_team]
            else:
                # A validated teammate, else the captain themselves.
                to_user = (
                    t.assignee_user_id
                    if t.assignee_user_id and t.assignee_user_id in allowed_users
                    else user.id
                )
                if to_user not in personal_lists:
                    personal_lists[to_user] = await self.tasks.ensure_personal_list(
                        scope, to_user, None
                    )
                list_id = personal_lists[to_user]
            # Chores belong to the household's Family list, which a captain doesn't run.
            kind = "work" if t.kind == "chore" else t.kind
            task_id = await self._insert(
                scope, user, t, list_id=list_id, kind=kind, status="assigned", tag_ids=tag_ids
            )
            await self.repo.set_assignee(scope, task_id, to_user, to_team)
            created += 1
            if to_team or (to_user and to_user != user.id):
                assigned += 1
        return created, assigned
