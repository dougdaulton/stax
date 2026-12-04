"""The public demo stays usable: a nightly reset, and an assistant that needs no key."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, time

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from app.adapters.sql.demo_reset import (
    DEMO_RESET_ON_KEY,
    NotADemoDatabase,
    next_reset,
    nightly_resets,
    parse_reset_at,
    reset_demo,
)
from app.adapters.sql.demo_seed import DEMO_ADMIN_ID_KEY, seed_demo
from app.adapters.sql.tables import AiMessageRow, SettingRow, TaskRow, UserRow
from app.adapters.standalone.notify import LogNotifier
from app.adapters.standalone.scripted_assistant import (
    SCRIPTED_NOTE,
    ScriptedAssistantModel,
    draft_tasks,
)
from app.api import create_app
from app.api.v1.assistant import assistant_model
from app.domain.assistant import AssigneeContext, admin_system_prompt, captain_system_prompt
from app.domain.clock import FixedClock

from .conftest import PERSONA, TENANT, client, make_settings, tx

pytestmark = pytest.mark.anyio


@pytest.fixture
async def demo_app(database_url, tmp_path):
    application = create_app(
        make_settings(database_url, demo=True, uploads_dir=str(tmp_path / "uploads")),
        clock=FixedClock(),
        notifier=LogNotifier(),
    )
    async with tx(application) as s:
        await seed_demo(
            s, tenant_id=TENANT, persona_id=PERSONA, clock=application.state.container.clock
        )
    yield application
    await application.state.container.close()


async def _reset(app) -> None:
    c = app.state.container
    async with tx(app) as s:
        await reset_demo(
            s,
            tenant_id=TENANT,
            persona_id=PERSONA,
            clock=c.clock,
            uploads_dir=c.settings.uploads_dir,
        )


async def _count(app, model, *where) -> int:
    async with tx(app) as s:
        return (await s.execute(select(func.count()).select_from(model).where(*where))).scalar_one()


async def _admin_client(app):
    c = client(app)
    r = await c.post("/api/v1/auth/demo", data={"username": "demo", "password": "demo"})
    assert r.status_code == 303
    return c


# ---------------------------------------------------------------- nightly reset


async def test_reset_puts_the_demo_back(demo_app, tmp_path):
    tasks_before = await _count(demo_app, TaskRow)
    users_before = await _count(demo_app, UserRow)
    async with tx(demo_app) as s:
        old_admin = (await s.get(SettingRow, DEMO_ADMIN_ID_KEY)).value
    # A visitor's afternoon: a rude task and a photo.
    c = await _admin_client(demo_app)
    r = await c.post("/api/v1/tasks", json={"title": "something rude"})
    assert r.status_code == 201
    photo = tmp_path / "uploads" / "task-1" / "a.jpg"
    photo.parent.mkdir(parents=True)
    photo.write_bytes(b"jpeg")
    await c.aclose()

    demo_app.state.container.clock.at = datetime(2026, 7, 16, 11, 0, tzinfo=UTC)
    await _reset(demo_app)

    assert await _count(demo_app, TaskRow, TaskRow.title == "something rude") == 0
    assert await _count(demo_app, TaskRow) == tasks_before
    assert await _count(demo_app, UserRow) == users_before
    assert not photo.parent.exists() and (tmp_path / "uploads").is_dir()
    async with tx(demo_app) as s:
        assert (await s.get(SettingRow, DEMO_RESET_ON_KEY)).value == "2026-07-16"
        # Fresh people, and the demo login follows the new admin.
        new_admin = (await s.get(SettingRow, DEMO_ADMIN_ID_KEY)).value
        assert new_admin != old_admin
        assert (await s.get(UserRow, new_admin)).name == "Dana Rivera"
    c = await _admin_client(demo_app)
    assert (await c.get("/api/v1/auth/me")).json()["name"] == "Dana Rivera"
    await c.aclose()


async def test_reset_refuses_a_database_that_isnt_a_demo(app):
    async with tx(app) as s:
        s.add(UserRow(name="Real Person", email="real@example.com", role="admin"))
    with pytest.raises(NotADemoDatabase):
        async with tx(app) as s:
            await reset_demo(
                s, tenant_id=TENANT, persona_id=PERSONA, clock=app.state.container.clock
            )
    async with tx(app) as s:
        assert (await s.execute(select(func.count()).select_from(UserRow))).scalar_one() == 1


def test_next_reset_is_four_in_the_morning_household_time():
    la = "America/Los_Angeles"
    four = time(4, 0)
    # 17:00 UTC on Jul 15 is 10:00 in LA: next is 04:00 on the 16th = 11:00 UTC.
    assert next_reset(datetime(2026, 7, 15, 17, 0, tzinfo=UTC), four, la) == datetime(
        2026, 7, 16, 11, 0, tzinfo=UTC
    )
    # Exactly at the reset time: the next one, not this one again.
    assert next_reset(datetime(2026, 7, 16, 11, 0, tzinfo=UTC), four, la) == datetime(
        2026, 7, 17, 11, 0, tzinfo=UTC
    )
    # Across the November clock change, still 04:00 local (now 12:00 UTC).
    assert next_reset(datetime(2026, 11, 1, 6, 0, tzinfo=UTC), four, la) == datetime(
        2026, 11, 1, 12, 0, tzinfo=UTC
    )


def test_reset_time_setting():
    assert parse_reset_at("04:00") == time(4, 0)
    assert parse_reset_at("") is None
    for bad in ("4am", "24:00", "4:00"):
        with pytest.raises(ValidationError):
            make_settings("postgresql+asyncpg://stax@localhost/never", demo_reset_at=bad)


async def test_nightly_loop_waits_then_resets_and_survives_a_failure():
    clock = FixedClock(at=datetime(2026, 7, 15, 17, 0, tzinfo=UTC))
    waits: list[float] = []
    runs: list[datetime] = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)
        if len(waits) == 3:
            raise asyncio.CancelledError
        clock.at = next_reset(clock.at, time(4, 0), "UTC")

    async def run() -> None:
        runs.append(clock.at)
        if len(runs) == 1:
            raise RuntimeError("database away")

    with pytest.raises(asyncio.CancelledError):
        await nightly_resets(run, clock=clock, at=time(4, 0), timezone="UTC", sleep=sleep)
    assert waits[0] == 11 * 3600  # 17:00 -> 04:00
    assert waits[1] == 24 * 3600
    assert runs == [
        datetime(2026, 7, 16, 4, 0, tzinfo=UTC),
        datetime(2026, 7, 17, 4, 0, tzinfo=UTC),
    ]


# ---------------------------------------------------------------- scripted assistant

CTX = AssigneeContext(
    users=[("u-rosa", "Rosa Delgado"), ("u-theo", "Theo Park")],
    teams=[("t-yard", "Yard Crew")],
)


def test_scripted_drafts_read_lines_shortcuts_and_assignees():
    system = admin_system_prompt("Dana", CTX, "2026-07-15")
    text = (
        "Things for this week:\n"
        "- Mow the lawn $20 to Rosa every:week\n"
        "2. clean gutters !p1 due:sat #yard for the Yard Crew\n"
        "Fix the gate @Theo; buy mulch"
    )
    drafts = draft_tasks(text, system)
    assert [d["title"] for d in drafts] == [
        "Things for this week:",
        "Mow the lawn",
        "Clean gutters",
        "Fix the gate",
        "Buy mulch",
    ]
    mow, gutters, gate = drafts[1], drafts[2], drafts[3]
    assert (mow["valueCents"], mow["recurrence"], mow["assigneeUserId"]) == (
        2000,
        "weekly",
        "u-rosa",
    )
    assert mow["assigneeName"] == "Rosa Delgado"
    assert (gutters["priority"], gutters["dueDate"], gutters["tags"]) == (
        "p1",
        "2026-07-18",
        ["yard"],
    )
    assert (gutters["assigneeTeamId"], gutters["assigneeName"]) == ("t-yard", "Yard Crew")
    assert gate["assigneeUserId"] == "u-theo"
    assert "assigneeUserId" not in drafts[4]


def test_scripted_reads_the_captain_prompt_too():
    system = captain_system_prompt(CTX, "2026-07-15")
    [d] = draft_tasks("Rake leaves to Theo", system)
    assert d["assigneeUserId"] == "u-theo"


async def test_demo_assistant_works_without_a_key_and_commits(demo_app):
    c = await _admin_client(demo_app)
    assert (await c.get("/api/v1/settings/ai/configured")).json() == {"configured": True}
    r = await c.put("/api/v1/settings/ai", json={"key": "sk-ant-visitor-key"})
    assert r.status_code == 403

    convo = (await c.post("/api/v1/assistant/conversations")).json()
    r = await c.post(
        f"/api/v1/assistant/conversations/{convo['id']}/messages",
        json={"text": "Power-wash the deck $60 to Rosa\nSweep the garage"},
    )
    assert r.status_code == 200, r.text
    reply = r.json()["assistantMessage"]
    assert SCRIPTED_NOTE in reply["content"]
    deck, sweep = reply["proposal"]
    assert deck["assigneeName"] == "Rosa Delgado" and deck["valueCents"] == 6000
    assert sweep["assigneeUserId"] is None

    r = await c.post(f"/api/v1/assistant/messages/{reply['id']}/commit", json={})
    assert r.status_code == 200, r.text
    assert r.json() == {"created": 2, "assigned": 1}
    assert await _count(demo_app, AiMessageRow, AiMessageRow.committed_at.is_not(None)) >= 1
    await c.aclose()


async def test_a_real_key_is_never_used_in_the_demo(database_url):
    application = create_app(
        make_settings(database_url, demo=True, anthropic_api_key="sk-ant-real"),
        clock=FixedClock(),
        notifier=LogNotifier(),
    )
    model = assistant_model(None, application.state.container)  # type: ignore[arg-type]
    assert isinstance(model, ScriptedAssistantModel)
    await application.state.container.close()
