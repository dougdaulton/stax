"""A stand-in for Claude in the public demo: same port, no key, no network, no cost.

The demo has to show the assistant working without an Anthropic key, and a
public page that anyone can type into must never spend money. This model
answers the same ``propose_task_list`` tool call Claude would, from a simple
reading of the visitor's last message:

- one task per line (bullets and numbering stripped; ``;`` also splits);
- Stax's quick-add shortcuts on each line: ``$20``, ``!p1``, ``#tag``,
  ``@category``, ``due:sat``, ``every:week``;
- "to Rosa", "for the Yard Crew", "@Rosa" or a leading "Rosa," / "Rosa can"
  names an assignee, matched against the people and teams listed in the system
  prompt (the same lists Claude gets);
- a line that is only thanks or a greeting drafts nothing.

Its reply says plainly that it's a script, so nobody mistakes it for Claude.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from ...domain.assistant import TOOL_NAME, ChatTurn, ModelReply, ToolCall
from ...domain.rules import parse_quick_add
from ...domain.tasks import strip_list_prefix

SCRIPTED_NOTE = (
    "This demo's assistant is a simple script, not Claude: it reads one task per line "
    "and the $, !p1, #tag, due: and every: shortcuts."
)
NOTHING_FOUND = (
    "Paste a list, one task per line (try “Mow the lawn $20 to Rosa every:week”). " + SCRIPTED_NOTE
)

_TODAY = re.compile(r"Today is (\d{4}-\d{2}-\d{2})")
_ENTRY = re.compile(r"^- (.+?) — id: (\S+)$")
_PEOPLE_HEADINGS = ("Workers you can assign to:", "Teammates the captain can assign to:")
_TEAM_HEADINGS = ("Teams you can assign to:", "Teams the captain can assign to:")
_PLEASANTRY = re.compile(
    r"^(thanks|thank you|thx|ok|okay|great|perfect|cool|hi|hello|hey|bye)\b[^a-z]*"
    r"(that'?s (all|everything|it)( for now)?)?[.! ]*$",
    re.IGNORECASE,
)


def _section(system: str, headings: Sequence[str]) -> list[tuple[str, str]]:
    """``(id, name)`` for each ``- Name — id: X`` line under one of ``headings``."""
    out: list[tuple[str, str]] = []
    lines = system.splitlines()
    for i, line in enumerate(lines):
        if line.strip() in headings:
            for entry in lines[i + 1 :]:
                m = _ENTRY.match(entry.strip())
                if not m:
                    break
                out.append((m[2], m[1]))
    return out


def _today(system: str) -> date:
    m = _TODAY.search(system)
    return date.fromisoformat(m[1]) if m else date.today()


def _assignee(
    line: str, people: list[tuple[str, str]], teams: list[tuple[str, str]]
) -> tuple[str, dict[str, Any]]:
    """Find "to/for/@ Name" in the line; return the line without it, and the placement."""
    candidates: list[tuple[str, str, str]] = []  # (phrase, kind, id)
    for tid, name in teams:
        candidates.append((name, "team", tid))
    for uid, name in people:
        candidates.append((name, "user", uid))
        first = name.split()[0]
        if first != name:
            candidates.append((first, "user", uid))
    # Longest phrase first, so "Yard Crew" wins over a person called "Yard".
    for phrase, kind, ident in sorted(candidates, key=lambda c: -len(c[0])):
        name_re = re.escape(phrase)
        pattern = re.compile(
            rf"(?:\s+(?:to|for)\s+(?:the\s+)?|\s*@){name_re}\b"
            # or leading: "Theo, sweep the patio", "Maya can water the plants"
            rf"|^(?:the\s+)?{name_re}(?:,|:|\s+(?:can|should|will|to)\b)",
            re.IGNORECASE,
        )
        m = pattern.search(line)
        if not m:
            continue
        rest = (line[: m.start()] + line[m.end() :]).strip()
        name = next(n for i, n in (teams if kind == "team" else people) if i == ident)
        key = "assigneeTeamId" if kind == "team" else "assigneeUserId"
        return rest, {key: ident, "assigneeName": name}
    return line, {}


def draft_tasks(text: str, system: str) -> list[dict[str, Any]]:
    """The tool input Claude would send for ``text``, read the scripted way."""
    today = _today(system)
    people = _section(system, _PEOPLE_HEADINGS)
    teams = _section(system, _TEAM_HEADINGS)
    tasks: list[dict[str, Any]] = []
    for raw in re.split(r"[\n;]", text):
        line = strip_list_prefix(raw.strip())
        if not line or _PLEASANTRY.match(line):
            continue
        line, placement = _assignee(line, people, teams)
        q = parse_quick_add(line, today)
        title = q.title.strip().rstrip(".")
        if not title:
            continue
        tasks.append(
            {
                "title": title[0].upper() + title[1:],
                "notes": None,
                "category": q.category,
                "priority": q.priority,
                "valueCents": q.value_cents,
                "dueDate": q.due_date.isoformat() if q.due_date else None,
                "recurrence": q.recurrence,
                "kind": "work",
                "tags": list(q.tags),
                **placement,
            }
        )
    return tasks


class ScriptedAssistantModel:
    """``AssistantModel`` without a model: see the module docstring."""

    async def configured(self) -> bool:
        return True

    async def respond(
        self,
        *,
        system: str,
        tools: Sequence[Mapping[str, Any]],
        messages: Sequence[ChatTurn],
        max_tokens: int,
    ) -> ModelReply:
        last = next((m.content for m in reversed(messages) if m.role == "user"), "")
        tasks = draft_tasks(last, system)
        if not tasks:
            return ModelReply(text=NOTHING_FOUND)
        n = len(tasks)
        noun = "task" if n == 1 else "tasks"
        return ModelReply(
            text=f"I've drafted {n} {noun} below. Review and hit Commit. {SCRIPTED_NOTE}",
            tool_calls=[ToolCall(name=TOOL_NAME, input={"tasks": tasks})],
        )
