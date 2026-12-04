"""The cases the assistant eval scores: what a household admin or captain types,
and the draft tasks a good answer contains.

Each case checks only the fields it names. ``keywords`` find the matching
draft (every word must be in its title, any case); ``assignee`` is a person's
or team's id, or ``None`` for "leave it unassigned". Today is always
Wednesday 2026-07-15, so "Saturday" is 2026-07-18.

The cases are written for what people actually type, not for any one model:
the scripted demo stand-in is expected to miss the ones in plain prose.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from ..domain.assistant import AssigneeContext

TODAY = "2026-07-15"
OWNER = "Dana"

# The household the cases talk about (fictional).
HOUSEHOLD = AssigneeContext(
    users=[
        ("u-rosa", "Rosa Delgado"),
        ("u-theo", "Theo Park"),
        ("u-maya", "Maya Rivera"),
    ],
    teams=[("t-yard", "Yard Crew"), ("t-pool", "Pool Team")],
)
# A captain on the Yard Crew sees only their teammates and their team.
YARD_CAPTAIN = AssigneeContext(
    users=[("u-theo", "Theo Park"), ("u-maya", "Maya Rivera")],
    teams=[("t-yard", "Yard Crew")],
)

UNSET: Any = object()  # "this case doesn't check that field"


@dataclass(frozen=True)
class Expected:
    keywords: tuple[str, ...]
    assignee: str | None = UNSET
    value_cents: int | None = UNSET
    due_date: str | None = UNSET
    recurrence: str | None = UNSET
    priority: str = UNSET
    kind: str = UNSET

    def checks(self) -> dict[str, Any]:
        """The fields this task is scored on (title match aside)."""
        names = ("assignee", "value_cents", "due_date", "recurrence", "priority", "kind")
        return {n: getattr(self, n) for n in names if getattr(self, n) is not UNSET}


@dataclass(frozen=True)
class Case:
    id: str
    what: str  # one line for the results table
    text: str
    tasks: tuple[Expected, ...] = field(default_factory=tuple)
    mode: Literal["admin", "captain"] = "admin"

    @property
    def context(self) -> AssigneeContext:
        return YARD_CAPTAIN if self.mode == "captain" else HOUSEHOLD


CASES: tuple[Case, ...] = (
    Case(
        "shortcuts",
        "Bulleted list with Stax shortcuts",
        "- Mow the lawn $20 to Rosa every:week\n- Clean gutters !p1 due:sat\n- Buy mulch",
        (
            Expected(("mow", "lawn"), assignee="u-rosa", value_cents=2000, recurrence="weekly"),
            Expected(("gutters",), priority="p1", due_date="2026-07-18", assignee=None),
            Expected(("mulch",), assignee=None, value_cents=None),
        ),
    ),
    Case(
        "numbered",
        "Numbered list, one owner each",
        "1. Power-wash the deck $60 for Theo\n2. Skim the pool for the Pool Team\n3. Weed the beds",
        (
            Expected(("deck",), assignee="u-theo", value_cents=6000),
            Expected(("pool",), assignee="t-pool"),
            Expected(("weed",), assignee=None),
        ),
    ),
    Case(
        "ask-in-prose",
        "One job asked in a sentence",
        "Can you have Theo wash both cars on Saturday? It's worth $15.",
        (Expected(("wash",), assignee="u-theo", value_cents=1500, due_date="2026-07-18"),),
    ),
    Case(
        "team-in-prose",
        "Two jobs for a team, by day name",
        "The yard crew should trim the hedges and rake the back lawn this Friday.",
        (
            Expected(("hedges",), assignee="t-yard", due_date="2026-07-17"),
            Expected(("rake",), assignee="t-yard", due_date="2026-07-17"),
        ),
    ),
    Case(
        "repeat-in-words",
        "Repeat and pay said in words",
        "Rosa takes the trash and recycling out every week, $5 each time.",
        (Expected(("trash",), assignee="u-rosa", value_cents=500, recurrence="weekly"),),
    ),
    Case(
        "chore",
        "A family chore stays unassigned",
        "Add a daily chore for the kids: feed the fish.",
        (Expected(("fish",), kind="chore", recurrence="daily", assignee=None),),
    ),
    Case(
        "paragraph",
        "Three jobs buried in a paragraph",
        "This weekend we need to clean out the garage, and somebody has to fix the squeaky "
        "back door. Oh, and order more dog food.",
        (
            Expected(("garage",)),
            Expected(("door",)),
            Expected(("dog", "food")),
        ),
    ),
    Case(
        "urgent",
        "Urgency and 'today' in words",
        "URGENT: the basement is flooding, call a plumber today.",
        (Expected(("plumber",), priority="p1", due_date=TODAY),),
    ),
    Case(
        "cents-tomorrow",
        "Dollars and cents, due tomorrow",
        "Pick up the dry cleaning tomorrow, $7.50",
        (Expected(("dry", "cleaning"), value_cents=750, due_date="2026-07-16"),),
    ),
    Case(
        "monthly",
        "Monthly in words",
        "Change the furnace filter once a month.",
        (Expected(("filter",), recurrence="monthly"),),
    ),
    Case(
        "stranger",
        "Someone not in the household stays unassigned",
        "Ask Jordan to paint the fence.",
        (Expected(("paint", "fence"), assignee=None),),
    ),
    Case(
        "chit-chat",
        "Nothing to do: no tasks",
        "Thanks, that's everything for now!",
        (),
    ),
    Case(
        "captain",
        "Captain hands out work to teammates",
        "Theo, sweep the patio; Maya can water the planters for $3",
        (
            Expected(("sweep",), assignee="u-theo"),
            Expected(("water",), assignee="u-maya", value_cents=300),
        ),
        mode="captain",
    ),
    Case(
        "captain-team",
        "Captain gives a job to the whole team",
        "Whole yard crew: haul the brush pile to the curb by Saturday",
        (Expected(("brush",), assignee="t-yard", due_date="2026-07-18"),),
        mode="captain",
    ),
)
