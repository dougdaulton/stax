"""The portfolio demo household (DEMO=1 only), seeded once at startup.

A port of the old lib/demo/seed.ts: an invented "family + hired help"
household with about eight weeks of lived-in history across every feature
(backlog, chores, open and finished jobs, paid history, the pool, projects
with dependencies and members, work days with crew answers, comments, the
roadmap with votes, archived assistant chats, an audit trail). Every person
and task is fictional. Times are relative to the clock, so the demo always
looks current.

Idempotent: the ``demo_seeded`` setting holds ``DEMO_SEED_VERSION`` once done
(bump it to force a reseed on a fresh database). ``demo_admin_user_id`` tells
the demo login which person is the admin.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.clock import Clock
from .tables import (
    AiConversationRow,
    AiMessageRow,
    AuditLogRow,
    ListRow,
    PoolClaimRow,
    ProjectInviteRow,
    ProjectMemberRow,
    ProjectRow,
    RoadmapItemRow,
    RoadmapVoteRow,
    SettingRow,
    TagRow,
    TaskCommentRow,
    TaskDependencyRow,
    TaskRow,
    TaskTagRow,
    TeamMemberRow,
    TeamRow,
    UserRow,
)

log = logging.getLogger("stax.demo")

DEMO_SEED_VERSION = "1"
DEMO_SEEDED_KEY = "demo_seeded"
DEMO_ADMIN_ID_KEY = "demo_admin_user_id"

CLOSED = ("done", "verified", "paid")

# key, name, role, payment method, handle (made-up handles, not real accounts)
PEOPLE: list[tuple[str, str, str, str | None, str | None]] = [
    ("dana", "Dana Rivera", "admin", "venmo", "@demo-dana-example"),
    ("sam", "Sam Rivera", "captain", "venmo", "@demo-sam-example"),
    ("mateo", "Mateo Rivera", "member", "cashapp", "$DemoMateoExample"),
    ("priya", "Priya Rivera", "member", "cashapp", "$DemoPriyaExample"),
    ("ivy", "Ivy Rivera", "member", "cash", None),
    ("cal", "Cal Nguyen", "captain", "paypal", "cal.nguyen@example.com"),
    ("rosa", "Rosa Delgado", "member", "venmo", "@demo-rosa-example"),
    ("theo", "Theo Park", "member", "zelle", "theo.park@example.com"),
    ("nadia", "Nadia Osei", "member", "venmo", "@demo-nadia-example"),
    ("ben", "Ben Fisher", "member", "cashapp", "$DemoBenExample"),
    ("luz", "Luz Marín", "member", "paypal", "luz.marin@example.com"),
]

TEAMS: list[tuple[str, str, bool, list[str]]] = [
    ("family", "Family", True, ["sam", "mateo", "priya", "ivy"]),
    ("yard", "Yard Crew", False, ["cal", "rosa", "theo", "ben"]),
    ("inside", "Inside Crew", False, ["cal", "nadia", "luz"]),
]

TAGS: dict[str, str] = {
    "yard": "#16a34a",
    "kitchen": "#d97706",
    "garage": "#6b7280",
    "cleaning": "#0891b2",
    "repair": "#7c3aed",
    "paint": "#db2777",
    "urgent": "#dc2626",
    "weekend": "#2563eb",
    "seasonal": "#ca8a04",
}

# title, who, value, created days ago, done days ago, category, tags
PAID_HISTORY: list[tuple[str, str, int, int, int, str, list[str]]] = [
    ("Repaint the fence", "ben", 8000, 52, 49, "Repairs", ["paint"]),
    ("Clean all the windows", "luz", 4000, 47, 45, "Cleaning", ["cleaning"]),
    ("Haul yard waste to the dump", "theo", 3500, 44, 42, "Yard", ["yard"]),
    ("Assemble the new shelving", "rosa", 3000, 40, 38, "Garage", ["garage", "repair"]),
    ("Scrub the patio & furniture", "nadia", 2500, 35, 33, "Cleaning", ["cleaning"]),
    ("Fix leaky bathroom faucet", "ben", 4500, 30, 28, "Repairs", ["repair", "urgent"]),
    ("Plant fall bulbs", "theo", 3000, 26, 24, "Yard", ["yard", "seasonal"]),
    ("Reorganize the coat closet", "priya", 800, 21, 19, "Cleaning", ["cleaning"]),
    ("Wash both cars", "mateo", 1500, 16, 14, "Errands", []),
    ("Detail the grill for winter", "rosa", 2000, 12, 10, "Yard", ["seasonal"]),
    ("Touch up baseboards", "luz", 2500, 10, 9, "Repairs", ["paint"]),
]

# title, description, status, up voters, down voters
ROADMAP: list[tuple[str, str, str, list[str], list[str]]] = [
    (
        "Dark mode",
        "A night-friendly theme for the app.",
        "planned",
        ["sam", "cal", "rosa", "theo", "nadia"],
        [],
    ),
    (
        "Recurring pay schedules",
        "Auto-pay weekly allowance for finished chores.",
        "proposed",
        ["mateo", "priya", "ivy"],
        ["ben"],
    ),
    (
        "Photo proof on more jobs",
        "Let me require a photo per task type.",
        "building",
        ["dana", "luz", "rosa"],
        [],
    ),
    (
        "Weather on work days",
        "Show the forecast right on the work-day card.",
        "shipped",
        ["theo", "ben", "cal", "nadia"],
        [],
    ),
    (
        "Leaderboard",
        "Friendly ranking of who finished the most this week.",
        "proposed",
        ["mateo", "ivy"],
        ["priya", "sam"],
    ),
]


async def seed_demo(s: AsyncSession, *, tenant_id: str, persona_id: str, clock: Clock) -> bool:
    """Seed once; return True if it seeded, False if already there."""
    marker = await s.get(SettingRow, DEMO_SEEDED_KEY)
    if marker is not None and marker.value == DEMO_SEED_VERSION:
        return False
    await _Seeder(s, tenant_id, persona_id, clock).run()
    now = clock.now()
    if marker is None:
        s.add(SettingRow(key=DEMO_SEEDED_KEY, value=DEMO_SEED_VERSION, updated_at=now))
    else:
        marker.value = DEMO_SEED_VERSION
        marker.updated_at = now
    await s.flush()
    return True


class _Seeder:
    def __init__(self, s: AsyncSession, tenant_id: str, persona_id: str, clock: Clock) -> None:
        self.s = s
        self.scope = {"tenant_id": tenant_id, "persona_id": persona_id}
        self.now = clock.now()
        self.today = clock.today()
        self.uid: dict[str, str] = {}
        self.tid: dict[str, str] = {}
        self.tag_id: dict[str, str] = {}
        self.personal_list: dict[str, str] = {}
        self.team_list: dict[str, str] = {}
        self.master_list = ""
        self.kitchen_id = ""
        self.saturday_id = ""

    # ---- time helpers (relative to the clock) ----

    def days_ago(self, n: int) -> datetime:
        return self.now - timedelta(days=n)

    def date_in(self, n: int) -> date:
        return self.today + timedelta(days=n)

    def date_ago(self, n: int) -> date:
        return self.today - timedelta(days=n)

    async def _add(self, row: Any) -> Any:
        self.s.add(row)
        await self.s.flush()
        return row

    # ---- building blocks ----

    async def master(
        self,
        title: str,
        *,
        kind: str = "work",
        category: str | None = None,
        priority: str = "p2",
        value_cents: int | None = None,
        due_in_days: int | None = None,
        tags: list[str] | None = None,
        created_days_ago: int = 30,
        status: str = "backlog",
        photo_required: bool = False,
        project_id: str | None = None,
        notes: str | None = None,
    ) -> str:
        created = self.days_ago(created_days_ago)
        row = await self._add(
            TaskRow(
                list_id=self.master_list,
                title=title,
                notes=notes,
                kind=kind,
                category=category,
                priority=priority,
                status=status,
                value_cents=value_cents,
                due_date=None if due_in_days is None else self.date_in(due_in_days),
                photo_required=photo_required,
                project_id=project_id,
                created_by=self.uid["dana"],
                created_at=created,
                updated_at=created,
                **self.scope,
            )
        )
        for t in tags or []:
            self.s.add(TaskTagRow(task_id=row.id, tag_id=self.tag_id[t]))
        await self.s.flush()
        return row.id

    async def assign(
        self,
        master_id: str,
        *,
        user: str | None = None,
        team: str | None = None,
        status: str,
        completed_days_ago: int = 5,
        value_cents: int | None | object = ...,
        due_in_days: int | None | object = ...,
        created_days_ago: int = 20,
    ) -> str:
        """The worker's linked copy, with the master mirroring assignment and status,
        exactly as assigning plus the worker flow would leave them."""
        m = await self.s.get(TaskRow, master_id)
        assert m is not None
        created = self.days_ago(created_days_ago)
        dest = self.personal_list[user] if user else self.team_list[team or ""]
        to_user = self.uid[user] if user else None
        to_team = self.tid[team] if team else None
        completed = self.days_ago(completed_days_ago) if status in CLOSED else None
        verified = completed if status in ("verified", "paid") else None
        copy = await self._add(
            TaskRow(
                list_id=dest,
                title=m.title,
                notes=m.notes,
                kind=m.kind,
                category=m.category,
                priority=m.priority,
                status=status,
                value_cents=m.value_cents if value_cents is ... else value_cents,
                due_date=m.due_date if due_in_days is ... else self.date_in(due_in_days or 0),  # type: ignore[arg-type]
                photo_required=m.photo_required,
                source_task_id=master_id,
                assigned_to_user_id=to_user,
                assigned_team_id=to_team,
                completed_at=completed,
                completed_by_user_id=to_user if completed and to_user else None,
                verified_at=verified,
                created_by=self.uid["dana"],
                created_at=created,
                updated_at=created,
                **self.scope,
            )
        )
        m.status = status
        m.assigned_to_user_id = to_user
        m.assigned_team_id = to_team
        m.completed_at = completed
        m.verified_at = verified
        m.updated_at = created
        await self.s.flush()
        return copy.id

    async def _mark_done(self, task_id: str, days_ago: int) -> None:
        await self.s.execute(
            update(TaskRow)
            .where(TaskRow.id == task_id)
            .values(status="done", completed_at=self.days_ago(days_ago))
        )

    async def _project(self, **fields: Any) -> str:
        row = await self._add(ProjectRow(owner_user_id=self.uid["dana"], **fields, **self.scope))
        return row.id

    # ---- the household ----

    async def run(self) -> None:
        await self.people_lists_teams_tags()
        ids = await self.tasks()
        await self.projects()
        await self.workdays()
        await self.comments(ids)
        await self.roadmap()
        await self.assistant_history()
        await self.audit_trail(ids)
        existing = await self.s.get(SettingRow, DEMO_ADMIN_ID_KEY)
        if existing is None:
            self.s.add(
                SettingRow(key=DEMO_ADMIN_ID_KEY, value=self.uid["dana"], updated_at=self.now)
            )
        else:
            existing.value = self.uid["dana"]
            existing.updated_at = self.now
        await self.s.flush()

    async def people_lists_teams_tags(self) -> None:
        # 1 admin (Dana) + 10: a partner, three kids, and six hired helpers in crews.
        for key, name, role, pay, handle in PEOPLE:
            row = await self._add(
                UserRow(
                    name=name,
                    email=f"{key}@demo.stax",
                    email_verified=self.days_ago(56),
                    role=role,
                    payment_method=pay,
                    payment_handle=handle,
                    notify_pref="email",
                )
            )
            self.uid[key] = row.id

        master = await self._add(
            ListRow(name="Master List", type="master", owner_user_id=self.uid["dana"], **self.scope)
        )
        self.master_list = master.id
        for key, _, role, _, _ in PEOPLE:
            if role == "admin":
                continue
            row = await self._add(
                ListRow(name="My Jobs", type="personal", owner_user_id=self.uid[key], **self.scope)
            )
            self.personal_list[key] = row.id

        for key, name, is_family, members in TEAMS:
            team = await self._add(
                TeamRow(name=name, is_family=is_family, created_at=self.days_ago(56), **self.scope)
            )
            self.tid[key] = team.id
            for m in members:
                self.s.add(TeamMemberRow(team_id=team.id, user_id=self.uid[m]))
            team_list = await self._add(
                ListRow(name=name, type="team", team_id=team.id, **self.scope)
            )
            self.team_list[key] = team_list.id

        for name, color in TAGS.items():
            tag = await self._add(TagRow(name=name, color=color, **self.scope))
            self.tag_id[name] = tag.id

    async def tasks(self) -> dict[str, str]:
        m, a = self.master, self.assign
        ids: dict[str, str] = {}

        # Backlog on the master list (unassigned, varied).
        await m(
            "Rake and bag front-yard leaves",
            category="Yard",
            value_cents=2500,
            due_in_days=3,
            tags=["yard", "seasonal"],
            created_days_ago=6,
        )
        await m(
            "Deep-clean the fridge",
            category="Kitchen",
            priority="p3",
            value_cents=2000,
            due_in_days=7,
            tags=["kitchen", "cleaning"],
            created_days_ago=5,
        )
        await m(
            "Fix the squeaky back gate",
            category="Repairs",
            value_cents=1500,
            due_in_days=10,
            tags=["repair"],
            created_days_ago=4,
        )
        await m(
            "Sort winter clothes for donation",
            category="Cleaning",
            priority="p3",
            value_cents=1500,
            due_in_days=14,
            tags=["cleaning", "seasonal"],
            created_days_ago=3,
        )
        await m(
            "Pressure-wash the driveway",
            category="Yard",
            value_cents=4000,
            due_in_days=12,
            tags=["yard", "weekend"],
            created_days_ago=2,
        )
        await m(
            "Replace air filters (whole house)",
            category="Repairs",
            value_cents=1800,
            due_in_days=5,
            tags=["repair", "seasonal"],
            created_days_ago=8,
        )
        await m(
            "Touch-up paint in the hallway",
            category="Repairs",
            priority="p3",
            value_cents=3000,
            due_in_days=20,
            tags=["paint", "repair"],
            created_days_ago=9,
        )
        await m(
            "Organize the pantry",
            category="Kitchen",
            priority="p3",
            value_cents=1500,
            due_in_days=9,
            tags=["kitchen", "cleaning"],
            created_days_ago=1,
        )

        # Chores (family).
        dishes = await m(
            "Load & run the dishwasher",
            kind="chore",
            category="Kitchen",
            value_cents=300,
            tags=["kitchen"],
            created_days_ago=40,
        )
        await a(dishes, user="mateo", status="in_progress", created_days_ago=1)
        trash = await m(
            "Take out trash & recycling",
            kind="chore",
            category="Cleaning",
            value_cents=300,
            tags=["cleaning"],
            created_days_ago=40,
        )
        await a(trash, user="ivy", status="assigned", due_in_days=1, created_days_ago=1)
        vacuum = await m(
            "Vacuum living room & stairs",
            kind="chore",
            category="Cleaning",
            priority="p3",
            value_cents=500,
            tags=["cleaning"],
            created_days_ago=40,
        )
        await a(vacuum, user="priya", status="done", completed_days_ago=2, created_days_ago=4)

        # Open assignments (on the workers' /jobs).
        ids["a1"] = await m(
            "Mow the back lawn",
            category="Yard",
            value_cents=3000,
            tags=["yard"],
            created_days_ago=3,
        )
        await a(ids["a1"], user="theo", status="in_progress", due_in_days=0, created_days_ago=2)
        ids["a2"] = await m(
            "Clean out the rain gutters",
            category="Repairs",
            value_cents=5000,
            tags=["repair", "seasonal"],
            created_days_ago=3,
            priority="p1",
            photo_required=True,
        )
        await a(ids["a2"], user="ben", status="assigned", due_in_days=2, created_days_ago=2)
        a3 = await m(
            "Wipe down all kitchen cabinets",
            category="Kitchen",
            value_cents=2500,
            tags=["kitchen", "cleaning"],
            created_days_ago=3,
            priority="p3",
        )
        await a(a3, user="luz", status="assigned", due_in_days=3, created_days_ago=2)
        a4 = await m(
            "Weed and mulch the flower beds",
            category="Yard",
            value_cents=4500,
            tags=["yard", "weekend"],
            created_days_ago=4,
        )
        await a(a4, team="yard", status="assigned", due_in_days=4, created_days_ago=3)

        # Recently done (last 7 days).
        ids["d1"] = await m(
            "Sweep and organize the garage",
            category="Garage",
            value_cents=3500,
            tags=["garage", "cleaning"],
            created_days_ago=10,
        )
        await a(ids["d1"], user="rosa", status="done", completed_days_ago=2, created_days_ago=6)
        ids["d2"] = await m(
            "Trim the front hedges",
            category="Yard",
            value_cents=3000,
            tags=["yard"],
            created_days_ago=10,
            priority="p3",
        )
        await a(ids["d2"], user="theo", status="done", completed_days_ago=4, created_days_ago=7)

        # Paid history, spread over eight weeks.
        for title, who, value, created, done, cat, tags in PAID_HISTORY:
            mid = await m(
                title, category=cat, value_cents=value, tags=tags, created_days_ago=created
            )
            await a(
                mid,
                user=who,
                status="paid",
                completed_days_ago=done,
                created_days_ago=created - 1,
                value_cents=value,
            )

        # Waiting for review (done/verified, not paid yet).
        p1 = await m(
            "Power-wash the back deck",
            category="Yard",
            value_cents=4000,
            tags=["yard"],
            created_days_ago=8,
        )
        await a(p1, user="nadia", status="verified", completed_days_ago=3, created_days_ago=6)
        p2 = await m(
            "Fix wobbly stair railing",
            category="Repairs",
            value_cents=3500,
            tags=["repair"],
            created_days_ago=8,
            priority="p1",
        )
        await a(p2, user="ben", status="done", completed_days_ago=1, created_days_ago=6)

        # The pool (open, claimable).
        pool1 = await m(
            "Weekend: clear the side yard brush",
            kind="pool",
            category="Yard",
            value_cents=6000,
            tags=["yard", "weekend"],
            created_days_ago=5,
        )
        pool2 = await m(
            "Move firewood to the shed",
            kind="pool",
            category="Yard",
            priority="p3",
            value_cents=2500,
            tags=["yard", "seasonal"],
            created_days_ago=4,
        )
        await m(
            "Deep-clean the oven",
            kind="pool",
            category="Kitchen",
            priority="p3",
            value_cents=3000,
            tags=["kitchen", "cleaning"],
            created_days_ago=3,
        )
        self.s.add_all(
            [
                PoolClaimRow(
                    claimer_user_id=self.uid["rosa"],
                    task_ids=[pool1],
                    message="I can knock this out Saturday morning.",
                    status="pending",
                    created_at=self.days_ago(2),
                    **self.scope,
                ),
                PoolClaimRow(
                    claimer_user_id=self.uid["mateo"],
                    task_ids=[pool2],
                    message="I'll grab this after school.",
                    status="approved",
                    responded_at=self.days_ago(1),
                    created_at=self.days_ago(3),
                    **self.scope,
                ),
            ]
        )
        await self.s.flush()
        return ids

    async def projects(self) -> None:
        m = self.master
        kitchen = await self._project(
            name="Kitchen Refresh",
            type="project",
            status="active",
            notes="Freshen up the kitchen before the holidays.",
            created_at=self.days_ago(18),
            updated_at=self.days_ago(2),
        )
        self.kitchen_id = kitchen
        k_prep = await m(
            "Empty & clean all cabinets",
            kind="project",
            category="Kitchen",
            value_cents=2500,
            created_days_ago=16,
            project_id=kitchen,
            tags=["kitchen", "cleaning"],
        )
        k_paint = await m(
            "Paint the cabinets",
            kind="project",
            category="Kitchen",
            value_cents=12000,
            created_days_ago=16,
            project_id=kitchen,
            tags=["paint"],
        )
        k_hardware = await m(
            "Install new cabinet hardware",
            kind="project",
            category="Kitchen",
            value_cents=4000,
            created_days_ago=16,
            project_id=kitchen,
            tags=["repair"],
        )
        k_backsplash = await m(
            "Put up the new backsplash",
            kind="project",
            category="Kitchen",
            value_cents=9000,
            created_days_ago=16,
            project_id=kitchen,
            tags=["repair"],
        )
        # Paint waits for prep; hardware and backsplash wait for paint.
        for task, dep in ((k_paint, k_prep), (k_hardware, k_paint), (k_backsplash, k_paint)):
            self.s.add(
                TaskDependencyRow(
                    task_id=task, depends_on_task_id=dep, created_at=self.days_ago(15)
                )
            )
        self.s.add_all(
            [
                ProjectMemberRow(
                    project_id=kitchen, user_id=self.uid["luz"], created_at=self.days_ago(15)
                ),
                ProjectMemberRow(
                    project_id=kitchen, team_id=self.tid["inside"], created_at=self.days_ago(15)
                ),
            ]
        )
        await self.s.flush()
        await self._mark_done(k_prep, 3)

        yard = await self._project(
            name="Backyard Overhaul",
            type="project",
            status="active",
            notes="Get the backyard party-ready for spring.",
            created_at=self.days_ago(14),
            updated_at=self.days_ago(1),
        )
        await m(
            "Remove the old deck boards",
            kind="project",
            category="Yard",
            value_cents=6000,
            created_days_ago=12,
            project_id=yard,
            tags=["yard", "repair"],
        )
        await m(
            "Lay new sod along the fence",
            kind="project",
            category="Yard",
            value_cents=8000,
            created_days_ago=12,
            project_id=yard,
            tags=["yard"],
        )
        await m(
            "Build the raised garden beds",
            kind="project",
            category="Yard",
            value_cents=10000,
            created_days_ago=12,
            project_id=yard,
            tags=["yard", "weekend"],
        )
        self.s.add_all(
            [
                ProjectMemberRow(
                    project_id=yard, team_id=self.tid["yard"], created_at=self.days_ago(12)
                ),
                ProjectMemberRow(
                    project_id=yard, user_id=self.uid["cal"], created_at=self.days_ago(12)
                ),
            ]
        )
        await self.s.flush()

    async def workdays(self) -> None:
        m, uid = self.master, self.uid
        saturday_date = self.date_in(4)
        saturday = await self._project(
            name=f"Work Day {saturday_date.isoformat()}",
            type="workday",
            status="active",
            notes="Big yard push — bring gloves and water.",
            date=saturday_date,
            start_time=time(9),
            end_time=time(14),
            created_at=self.days_ago(5),
            updated_at=self.days_ago(1),
        )
        self.saturday_id = saturday
        await m(
            "Spread mulch across all beds",
            kind="project",
            category="Yard",
            value_cents=4000,
            created_days_ago=5,
            project_id=saturday,
            tags=["yard", "weekend"],
        )
        await m(
            "Edge all the walkways",
            kind="project",
            category="Yard",
            value_cents=3000,
            created_days_ago=5,
            project_id=saturday,
            tags=["yard"],
        )
        self.s.add_all(
            [
                ProjectInviteRow(
                    project_id=saturday,
                    user_id=uid["theo"],
                    status="accepted",
                    responded_at=self.days_ago(2),
                    created_at=self.days_ago(4),
                ),
                ProjectInviteRow(
                    project_id=saturday,
                    user_id=uid["ben"],
                    status="accepted",
                    responded_at=self.days_ago(2),
                    created_at=self.days_ago(4),
                ),
                ProjectInviteRow(
                    project_id=saturday,
                    user_id=uid["rosa"],
                    status="countered",
                    counter_date=self.date_in(5),
                    counter_note="Sunday works better for me — free all day.",
                    responded_at=self.days_ago(1),
                    created_at=self.days_ago(4),
                ),
                ProjectInviteRow(
                    project_id=saturday,
                    user_id=uid["cal"],
                    status="invited",
                    created_at=self.days_ago(4),
                ),
            ]
        )
        await self.s.flush()

        garage_date = self.date_ago(12)
        garage = await self._project(
            name=f"Work Day {garage_date.isoformat()}",
            type="workday",
            status="done",
            notes="Garage cleanout — hauled two loads to donation.",
            date=garage_date,
            start_time=time(10),
            end_time=time(13),
            created_at=self.days_ago(20),
            updated_at=self.days_ago(12),
        )
        g_task = await m(
            "Sort & box everything in the garage",
            kind="project",
            category="Garage",
            value_cents=5000,
            created_days_ago=20,
            project_id=garage,
            tags=["garage", "cleaning"],
        )
        await self._mark_done(g_task, 12)
        self.s.add_all(
            [
                ProjectInviteRow(
                    project_id=garage,
                    user_id=uid["rosa"],
                    status="accepted",
                    responded_at=self.days_ago(15),
                    created_at=self.days_ago(19),
                ),
                ProjectInviteRow(
                    project_id=garage,
                    user_id=uid["nadia"],
                    status="accepted",
                    responded_at=self.days_ago(15),
                    created_at=self.days_ago(19),
                ),
                ProjectInviteRow(
                    project_id=garage,
                    user_id=uid["ben"],
                    status="declined",
                    responded_at=self.days_ago(16),
                    created_at=self.days_ago(19),
                ),
            ]
        )
        await self.s.flush()

    async def comments(self, ids: dict[str, str]) -> None:
        uid = self.uid
        self.s.add_all(
            [
                TaskCommentRow(
                    task_id=ids["a2"],
                    author_id=uid["ben"],
                    body="Is the tall ladder in the shed or the garage?",
                    created_at=self.days_ago(1),
                    **self.scope,
                ),
                TaskCommentRow(
                    task_id=ids["a2"],
                    author_id=uid["dana"],
                    body="Shed, left side. Thanks!",
                    read_at=self.days_ago(1),
                    created_at=self.days_ago(1),
                    **self.scope,
                ),
                TaskCommentRow(
                    task_id=ids["a1"],
                    author_id=uid["theo"],
                    body="Started — front strip is done, doing the back now.",
                    created_at=self.days_ago(0),
                    **self.scope,
                ),
            ]
        )
        await self.s.flush()

    async def roadmap(self) -> None:
        for title, desc, status, up, down in ROADMAP:
            item = await self._add(
                RoadmapItemRow(
                    title=title,
                    description=desc,
                    status=status,
                    created_by=self.uid["dana"],
                    created_at=self.days_ago(30),
                    **self.scope,
                )
            )
            for key in up:
                self.s.add(RoadmapVoteRow(roadmap_item_id=item.id, user_id=self.uid[key], vote=1))
            for key in down:
                self.s.add(RoadmapVoteRow(roadmap_item_id=item.id, user_id=self.uid[key], vote=-1))
        await self.s.flush()

    async def assistant_history(self) -> None:
        dana = self.uid["dana"]
        conv1 = await self._add(
            AiConversationRow(
                owner_user_id=dana,
                title="Saturday yard list",
                created_at=self.days_ago(6),
                updated_at=self.days_ago(6),
                **self.scope,
            )
        )
        self.s.add_all(
            [
                AiMessageRow(
                    conversation_id=conv1.id,
                    role="user",
                    content=(
                        "Mow back lawn, weed the beds, spread mulch, edge the walkways. "
                        "Give Theo the mowing."
                    ),
                    created_at=self.days_ago(6),
                ),
                AiMessageRow(
                    conversation_id=conv1.id,
                    role="assistant",
                    content=(
                        "I drafted 4 tasks and assigned the mowing to Theo. "
                        "Review and commit when ready."
                    ),
                    created_at=self.days_ago(6),
                ),
            ]
        )
        conv2 = await self._add(
            AiConversationRow(
                owner_user_id=dana,
                title="Kitchen refresh planning",
                archived_at=self.days_ago(10),
                created_at=self.days_ago(17),
                updated_at=self.days_ago(12),
                **self.scope,
            )
        )
        self.s.add_all(
            [
                AiMessageRow(
                    conversation_id=conv2.id,
                    role="user",
                    content="Break the kitchen refresh into steps with the right order.",
                    created_at=self.days_ago(17),
                ),
                AiMessageRow(
                    conversation_id=conv2.id,
                    role="assistant",
                    content=(
                        "Suggested: clean cabinets → paint → hardware → backsplash, "
                        "with dependencies so painting waits on cleaning."
                    ),
                    created_at=self.days_ago(17),
                ),
            ]
        )
        await self.s.flush()

    async def audit_trail(self, ids: dict[str, str]) -> None:
        uid, tid = self.uid, self.tid
        entries: list[tuple[str, str, str, str, dict[str, Any] | None, int]] = [
            (uid["dana"], "team.created", "team", tid["yard"], {"name": "Yard Crew"}, 54),
            (uid["dana"], "member.preapproved", "user", uid["ben"], {"tracked": False}, 52),
            (uid["theo"], "job.completed", "task", ids["d2"], None, 4),
            (uid["rosa"], "job.completed", "task", ids["d1"], None, 2),
            (uid["dana"], "project.created", "project", self.kitchen_id, {"type": "project"}, 18),
            (
                uid["dana"],
                "workday.created",
                "project",
                self.saturday_id,
                {"date": self.date_in(4).isoformat()},
                5,
            ),
        ]
        for actor, action, entity, entity_id, meta, ago in entries:
            self.s.add(
                AuditLogRow(
                    actor_id=actor,
                    action=action,
                    entity=entity,
                    entity_id=entity_id,
                    meta=meta,
                    created_at=self.days_ago(ago),
                    **self.scope,
                )
            )
        await self.s.flush()
