"""Work days: create (validation, stacking, invites), the owner's and the crew's views,
answers and the owner's notifications, reschedule, cancel, plannable tasks, weather."""

from __future__ import annotations

from datetime import date

import httpx
import pytest
from sqlalchemy import select

from app.adapters.sql.tables import AuditLogRow, ProjectInviteRow, ProjectRow, TaskRow
from app.adapters.standalone.weather import OpenMeteoWeather, clear_cache
from app.api.v1.workdays import weather_source
from app.domain.workdays import DayWeather, c_to_f, summarize_weather

from .conftest import PERSONA, TENANT, tx
from .test_projects import add_task

pytestmark = pytest.mark.anyio

SAT = "2026-07-18"  # the fixed clock's today is Wed 2026-07-15


def sent(app) -> list[dict]:
    return app.state.container.notifier.sent


@pytest.fixture
async def crew(app, household):
    owner = await household.person("Dana", "admin")
    theo = await household.person("Theo", "member")
    ben = await household.person("Ben", "member")
    rosa = await household.person("Rosa", "member")
    return owner, theo, ben, rosa


async def create(c, **body) -> httpx.Response:
    payload = {"date": SAT, "taskIds": [], "inviteeIds": []} | body
    return await c.post("/api/v1/workdays", json=payload)


async def test_create_validation(app, household, crew):
    owner, theo, *_ = crew
    async with await household.client_for(owner) as c:
        cases = [
            ({"date": "18/07/2026"}, "Date must be YYYY-MM-DD"),
            ({"startTime": "9am", "inviteeIds": [theo]}, "Time must be HH:MM"),
            ({"inviteeIds": []}, "Invite at least one person"),
            ({"inviteeIds": [theo] * 21}, "Invite at most 20 people"),
            ({"date": "2026-07-14", "inviteeIds": [theo]}, "Pick today or a future date"),
        ]
        for body, message in cases:
            r = await create(c, **body)
            assert r.status_code == 422 and r.json()["message"] == message, body
        r = await create(c, inviteeIds=["nobody"])
        assert r.status_code == 404
        # Today is fine.
        assert (await create(c, date="2026-07-15", inviteeIds=[theo])).status_code == 201
    async with await household.client_for(theo) as c:
        assert (await create(c, inviteeIds=[theo])).status_code == 403
        assert (await c.get("/api/v1/workdays")).status_code == 403
        assert (await c.get("/api/v1/workdays/plannable")).status_code == 403


async def test_lifecycle_and_notifications(app, household, crew):
    owner, theo, ben, rosa = crew
    mulch = await add_task(app, household, owner, "Mulch beds", value_cents=4000, priority="p2")
    edge = await add_task(app, household, owner, "Edge walks", value_cents=3000, priority="p1")
    other_backlog = await add_task(app, household, owner, "Sweep", kind="pool")
    await add_task(app, household, owner, "Chore", kind="chore")  # not plannable
    await add_task(app, household, owner, "Assigned", assigned_to_user_id=ben)  # not plannable

    async with await household.client_for(owner) as c:
        plannable = (await c.get("/api/v1/workdays/plannable")).json()
        assert {t["id"] for t in plannable} == {mulch, edge, other_backlog}
        assert plannable[0]["id"] == edge  # p1 first

        r = await create(
            c,
            startTime="09:00",
            endTime="14:00",
            message="  Bring gloves  ",
            taskIds=[mulch, edge, mulch],
            inviteeIds=[theo, ben, rosa, theo],
        )
        assert r.status_code == 201
        wid = r.json()["id"]

    notes = sent(app)
    assert len(notes) == 3 and {n["user_id"] for n in notes} == {theo, ben, rosa}
    assert notes[0]["title"] == "🛠️ Work day Sat Jul 18"
    assert notes[0]["body"] == "09:00–14:00 — 2 jobs planned. Can you make it?"
    assert notes[0]["url"] == "/jobs"

    async with tx(app) as s:
        p = await s.get(ProjectRow, wid)
        assert (p.type, p.name, p.notes, p.status) == (
            "workday",
            f"Work Day {SAT}",
            "Bring gloves",
            "active",
        )  # noqa: E501
        assert (await s.get(TaskRow, mulch)).project_id == wid

    async with await household.client_for(owner) as c:
        [day] = (await c.get("/api/v1/workdays")).json()
        assert day["date"] == SAT and day["startTime"] == "09:00:00"
        assert day["status"] == "proposed" and day["message"] == "Bring gloves"
        assert [t["title"] for t in day["tasks"]] == ["Edge walks", "Mulch beds"]
        assert [i["name"] for i in day["invites"]] == ["Ben", "Rosa", "Theo"]
        assert day["acceptedCount"] == 0 and day["weather"] is None
        # Stacked tasks are no longer plannable.
        assert [t["id"] for t in (await c.get("/api/v1/workdays/plannable")).json()] == [
            other_backlog
        ]

    sent(app).clear()
    respond = f"/api/v1/workdays/{wid}/respond"
    async with await household.client_for(theo) as c:
        assert (await c.post(respond, json={"response": "accepted"})).status_code == 200
    async with await household.client_for(ben) as c:
        r = await c.post(respond, json={"response": "maybe"})
        assert r.json()["message"] == "Invalid response"
        r = await c.post(respond, json={"response": "countered"})
        assert r.json()["message"] == "Pick a date to suggest"
        r = await c.post(respond, json={"response": "countered", "counterDate": "2026-07-01"})
        assert r.json()["message"] == "Suggested date must be today or later"
        r = await c.post(
            respond,
            json={"response": "countered", "counterDate": "2026-07-19", "counterNote": " Sun? "},
        )
        assert r.status_code == 200
    async with await household.client_for(rosa) as c:
        assert (await c.post(respond, json={"response": "declined"})).status_code == 200
        mine = (await c.get("/api/v1/workdays/invites")).json()
        assert len(mine) == 1 and mine[0]["acceptedCount"] == 1
        assert [i["userId"] for i in mine[0]["invites"]] == [rosa]
        assert mine[0]["invites"][0]["status"] == "declined"

    assert [(n["user_id"], n["title"], n["body"], n["url"]) for n in sent(app)] == [
        (owner, "✅ Theo is in for Sat Jul 18", "Tap to see who's coming.", "/workdays"),
        (owner, "🔄 Ben suggests Sun Jul 19", "Sun?", "/workdays"),
        (owner, "❌ Rosa can't make Sat Jul 18", "Tap to see responses.", "/workdays"),
    ]

    # Theo drops out too: nobody is left in, so the owner is nudged.
    sent(app).clear()
    async with await household.client_for(theo) as c:
        await c.post(respond, json={"response": "declined"})
    assert [n["title"] for n in sent(app)] == [
        "❌ Theo can't make Sat Jul 18",
        "Everyone's out for Sat Jul 18",
    ]
    assert sent(app)[1]["body"] == "Tap to reschedule"

    async with await household.client_for(owner) as c:
        [day] = (await c.get("/api/v1/workdays")).json()
        ben_invite = next(i for i in day["invites"] if i["userId"] == ben)
        assert ben_invite == {
            "userId": ben,
            "name": "Ben",
            "status": "countered",
            "counterDate": "2026-07-19",
            "counterNote": "Sun?",
        }
        # A stranger to the day can't answer it.
        r = await c.post(respond, json={"response": "accepted"})
        assert r.status_code == 404 and r.json()["message"] == "You're not invited to this work day"

        # Reschedule: new date, times kept when not sent, answers reset, crew told.
        sent(app).clear()
        r = await c.post(f"/api/v1/workdays/{wid}/reschedule", json={"date": "2026-07-14"})
        assert r.json()["message"] == "Pick today or a future date"
        r = await c.post(
            f"/api/v1/workdays/{wid}/reschedule", json={"date": "2026-07-19", "endTime": "9pm"}
        )
        assert r.json()["message"] == "Times must be HH:MM"
        r = await c.post(
            f"/api/v1/workdays/{wid}/reschedule", json={"date": "2026-07-19", "endTime": None}
        )
        assert r.status_code == 200
        [day] = (await c.get("/api/v1/workdays")).json()
        assert day["date"] == "2026-07-19"
        assert day["startTime"] == "09:00:00" and day["endTime"] is None
        assert {i["status"] for i in day["invites"]} == {"invited"}
        assert all(i["counterDate"] is None for i in day["invites"])
        assert {n["user_id"] for n in sent(app)} == {theo, ben, rosa}
        assert sent(app)[0]["title"] == "📅 Work day moved to Sun Jul 19"
        assert sent(app)[0]["body"] == "Can you make the new date?"

        # Cancel: archived, crew told, invite answers refused.
        sent(app).clear()
        assert (await c.post(f"/api/v1/workdays/{wid}/cancel")).status_code == 200
        [day] = (await c.get("/api/v1/workdays")).json()
        assert day["status"] == "declined"
        assert sent(app)[0]["title"] == "🚫 Work day Sun Jul 19 is cancelled"
        assert sent(app)[0]["body"] == "No need to do anything — the day is off."
        assert (await c.post("/api/v1/workdays/nope/cancel")).status_code == 404

    async with await household.client_for(theo) as c:
        r = await c.post(respond, json={"response": "accepted"})
        assert r.status_code == 422 and r.json()["message"] == "This work day was cancelled"
        assert (await c.get("/api/v1/workdays/invites")).json() == []

    async with tx(app) as s:
        actions = [
            a.action
            for a in (
                await s.execute(select(AuditLogRow).where(AuditLogRow.entity == "project"))
            ).scalars()
        ]
        assert actions.count("workday.responded") == 4
        assert {"workday.created", "workday.rescheduled", "workday.cancelled"} <= set(actions)


async def test_owner_view_window_and_invitee_view(app, household, crew):
    owner, theo, ben, _ = crew
    async with tx(app) as s:
        scope = {"tenant_id": TENANT, "persona_id": PERSONA}

        def day(name, d, status="active"):
            return ProjectRow(
                name=name, type="workday", date=d, status=status, owner_user_id=owner, **scope
            )

        rows = [
            day("old done", date(2026, 7, 1), "done"),
            day("recent done", date(2026, 7, 10), "done"),
            day("past open", date(2026, 7, 2)),
            day("next", date(2026, 7, 20)),
            day("cancelled", date(2026, 7, 21), "archived"),
        ]
        s.add_all(rows)
        await s.flush()
        ids = {r.name: r.id for r in rows}
        for r in rows:
            s.add(ProjectInviteRow(project_id=r.id, user_id=theo, status="accepted"))
        s.add(ProjectInviteRow(project_id=ids["next"], user_id=ben, status="accepted"))

    async with await household.client_for(owner) as c:
        listed = [d["id"] for d in (await c.get("/api/v1/workdays")).json()]
        assert listed == [ids["past open"], ids["recent done"], ids["next"], ids["cancelled"]]
    async with await household.client_for(theo) as c:
        mine = (await c.get("/api/v1/workdays/invites")).json()
        assert [d["id"] for d in mine] == [ids["next"]]
        assert mine[0]["acceptedCount"] == 1  # Ben, not Theo


class FakeWeather:
    def __init__(self) -> None:
        self.asked: list[date] = []

    async def forecast(self, day: date) -> DayWeather | None:
        self.asked.append(day)
        return DayWeather(21.4, 12.0, 71, 54, 60, "Rain likely")


async def test_weather_only_for_upcoming_days_in_range(app, household, crew):
    owner, theo, *_ = crew
    fake = FakeWeather()
    app.dependency_overrides[weather_source] = lambda: fake
    async with await household.client_for(owner) as c:
        await create(c, inviteeIds=[theo])
        await create(c, date="2026-08-30", inviteeIds=[theo])  # beyond 16 days
        days = (await c.get("/api/v1/workdays")).json()
    assert fake.asked == [date(2026, 7, 18)]
    assert days[0]["weather"] == {
        "maxC": 21.4,
        "minC": 12.0,
        "maxF": 71,
        "minF": 54,
        "precipProbability": 60,
        "summary": "Rain likely",
    }
    assert days[1]["weather"] is None
    app.dependency_overrides.clear()


async def test_open_meteo_adapter():
    clear_cache()
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.params["start_date"] == "2026-07-19":
            return httpx.Response(500)
        return httpx.Response(
            200,
            json={
                "daily": {
                    "temperature_2m_max": [25.0],
                    "temperature_2m_min": [-0.5],
                    "precipitation_probability_max": [None],
                    "weathercode": [63],
                }
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        w = OpenMeteoWeather(http, 47.66, -117.43)
        got = await w.forecast(date(2026, 7, 18))
        assert got == DayWeather(25.0, -0.5, 77, 31, 0, "Rain likely")
        # Cached for an hour: no second request.
        assert await w.forecast(date(2026, 7, 18)) == got
        assert len(calls) == 1
        assert calls[0].url.params["latitude"] == "47.66"
        assert calls[0].url.params["daily"].startswith("temperature_2m_max")
        assert await w.forecast(date(2026, 7, 19)) is None
    clear_cache()


def test_weather_helpers():
    assert [c_to_f(x) for x in (0, 100, -40, 21.4)] == [32, 212, -40, 71]
    assert summarize_weather(0) == "Clear" and summarize_weather(2) == "Partly cloudy"
    assert summarize_weather(81) == "Rain likely" and summarize_weather(86) == "Snow likely"
    assert summarize_weather(99) == "Thunderstorms" and summarize_weather(-1) == "Mixed"
