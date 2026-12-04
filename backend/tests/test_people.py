"""People, teams, invites, badge counts and push subscriptions, through the API.

Real database (SQLite, and Postgres when TEST_POSTGRES_URL is set); the mailer
is the conftest's LogMailer.
"""

from __future__ import annotations

import re
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.adapters.sql.common import SqlAuditLog, ensure_master_list, ensure_team_list
from app.adapters.sql.people import SqlPeopleRepository
from app.adapters.sql.tables import (
    AuditLogRow,
    InviteRow,
    ListRow,
    PushSubRow,
    TaskCommentRow,
    TaskRow,
    TeamMemberRow,
    TeamRow,
    UserRow,
    WorkBlockRow,
)
from app.adapters.standalone.mail import LogMailer
from app.adapters.standalone.notify import LogNotifier
from app.api import create_app
from app.domain.clock import FixedClock
from app.domain.errors import Conflict
from app.domain.models import Principal
from app.domain.people import PeopleService

from .conftest import OTHER_TENANT, PERSONA, TENANT, Household, client, make_settings, tx

pytestmark = pytest.mark.anyio


async def _audit(app, action: str) -> list[AuditLogRow]:
    async with tx(app) as s:
        rows = await s.execute(select(AuditLogRow).where(AuditLogRow.action == action))
        return list(rows.scalars())


async def _admin(household: Household):
    uid = await household.person("Ada Admin", "admin")
    return uid, await household.client_for(uid)


# ---------------------------------------------------------------- guards


async def test_everything_here_is_admin_only(app, household):
    member = await household.person("Mo", "member")
    captain = await household.person("Cap", "captain")
    team_id = await _team(app, "Yard")
    for uid in (member, captain):
        c = await household.client_for(uid)
        calls = [
            c.get("/api/v1/people"),
            c.post("/api/v1/people", json={"name": "X"}),
            c.get("/api/v1/people/assignees"),
            c.post(f"/api/v1/people/{member}/deactivate"),
            c.put(f"/api/v1/people/{member}/role", json={"role": "admin"}),
            c.put(f"/api/v1/people/{member}/email", json={"email": "x@example.com"}),
            c.get("/api/v1/teams"),
            c.post("/api/v1/teams", json={"name": "T"}),
            c.delete(f"/api/v1/teams/{team_id}"),
            c.get(f"/api/v1/teams/{team_id}/members"),
            c.put(f"/api/v1/teams/{team_id}/members/{uid}"),
            c.delete(f"/api/v1/teams/{team_id}/members/{uid}"),
            c.post("/api/v1/invites", json={"name": "X", "email": "x@example.com"}),
            c.get("/api/v1/invites"),
            c.delete("/api/v1/invites/whatever"),
        ]
        for call in calls:
            r = await call
            assert r.status_code == 403, r.request.url
            assert r.json()["error"] == "admin_required"
        await c.aclose()
    async with client(app) as anon:
        assert (await anon.get("/api/v1/people")).status_code == 401
        assert (await anon.get("/api/v1/badge")).status_code == 401
    # Nothing was written by the refused calls.
    async with tx(app) as s:
        assert (await s.execute(select(TeamRow).where(TeamRow.name == "T"))).first() is None
        assert (await s.get(UserRow, member)).role == "member"


# ---------------------------------------------------------------- people


async def test_add_people_pending_and_tracked(app, household):
    _, c = await _admin(household)
    r = await c.post("/api/v1/people", json={"name": "  Pat  ", "email": " Pat@Example.com "})
    assert r.status_code == 201
    pat = r.json()["id"]
    tracked = (await c.post("/api/v1/people", json={"name": "Tiny", "email": ""})).json()["id"]

    people = {p["id"]: p for p in (await c.get("/api/v1/people")).json()}
    assert people[pat] == {
        "id": pat,
        "name": "Pat",
        "email": "pat@example.com",
        "phone": None,
        "paymentMethod": None,
        "role": "member",
        "pending": True,
    }
    assert people[tracked]["email"] is None and people[tracked]["pending"] is True
    # Email sending isn't configured in this app, so no courtesy email went out.
    assert app.state.container.mailer.sent == []

    dup = await c.post("/api/v1/people", json={"name": "Again", "email": "PAT@example.com"})
    assert dup.status_code == 409
    assert dup.json()["message"] == "Someone with that email is already in Stax"
    for bad, msg in (
        ({"name": "  "}, "Name is required"),
        ({"name": "x" * 121}, "Name is too long"),
        ({"name": "Ok", "email": "not-an-email"}, "Enter a valid email"),
    ):
        r = await c.post("/api/v1/people", json=bad)
        assert r.status_code == 422 and r.json()["message"] == msg

    rows = await _audit(app, "member.preapproved")
    assert sorted(str(r.meta) for r in rows) == sorted(
        [str({"email": "pat@example.com", "tracked": False}), str({"email": None, "tracked": True})]
    )
    await c.aclose()


async def test_pre_approved_member_signs_in_as_themselves(app, household):
    _, c = await _admin(household)
    pat = (await c.post("/api/v1/people", json={"name": "Pat", "email": "pat@example.com"})).json()
    async with client(app) as visitor:
        await visitor.post("/api/v1/auth/magic-link", data={"email": "pat@example.com"})
        token = re.search(r"token=([0-9a-f]{64})", app.state.container.mailer.sent[-1]["html"])[1]
        await visitor.post("/api/v1/auth/magic-link/consume", data={"token": token})
        assert (await visitor.get("/api/v1/auth/me")).json()["id"] == pat["id"]
    people = {p["id"]: p for p in (await c.get("/api/v1/people")).json()}
    assert people[pat["id"]]["pending"] is False
    await c.aclose()


async def test_add_person_sends_the_courtesy_email_when_mail_is_on(database_url):
    application = create_app(
        make_settings(database_url, resend_api_key="re_test"),
        clock=FixedClock(),
        mailer=LogMailer(),
        notifier=LogNotifier(),
    )
    household = Household(application)
    uid = await household.person("Ada <b>Admin</b>", "admin")
    c = await household.client_for(uid)
    await c.post("/api/v1/people", json={"name": "Pat", "email": "pat@example.com"})
    await c.post("/api/v1/people", json={"name": "No Mail"})
    sent = application.state.container.mailer.sent
    assert [m["to"] for m in sent] == ["pat@example.com"]
    assert sent[0]["subject"] == "Ada added you to Stax"
    assert "http://testserver" in sent[0]["html"] and "expires in 7 days" in sent[0]["html"]
    await c.aclose()
    await application.state.container.close()


async def test_deactivate_guards(app, household):
    admin, c = await _admin(household)
    other_admin = await household.person("Olive", "admin")
    member = await household.person("Mo")

    async def deactivate(uid: str):
        return await c.post(f"/api/v1/people/{uid}/deactivate")

    r = await deactivate(admin)
    assert r.status_code == 403 and r.json()["message"] == "You can't deactivate yourself"
    r = await deactivate(other_admin)
    assert r.status_code == 403 and r.json()["message"] == "Can't deactivate an admin"
    r = await deactivate("missing")
    assert r.status_code == 404 and r.json()["message"] == "User not found"

    assert (await deactivate(member)).status_code == 200
    async with tx(app) as s:
        assert (await s.get(UserRow, member)).deactivated_at is not None
    assert member not in {p["id"] for p in (await c.get("/api/v1/people")).json()}
    assert len(await _audit(app, "member.deactivated")) == 1
    await c.aclose()


async def test_role_changes_and_the_last_admin(app, household):
    admin, c = await _admin(household)
    kim = await household.person("Kim")

    async def set_role(uid: str, role: str):
        return await c.put(f"/api/v1/people/{uid}/role", json={"role": role})

    r = await set_role(admin, "member")
    assert r.status_code == 403 and r.json()["message"] == "You can't change your own role"
    r = await set_role(kim, "owner")
    assert r.status_code == 422 and r.json()["message"] == "Invalid role"
    assert (await set_role("missing", "member")).status_code == 404

    assert (await set_role(kim, "captain")).status_code == 200
    assert (await set_role(kim, "admin")).status_code == 200
    # Two admins: Kim can be demoted again...
    assert (await set_role(kim, "member")).status_code == 200
    rows = await _audit(app, "user.role_changed")
    assert [r.meta["role"] for r in rows] == ["captain", "admin", "member"]
    await c.aclose()


async def test_cannot_demote_the_last_active_admin(app, household):
    """Through the API the caller is an active admin, so another admin always
    remains; the rule still guards the service for any other caller."""
    sole = await household.person("Sole", "admin")
    stale = await household.person("Stale", "admin")
    async with tx(app) as s:
        (await s.get(UserRow, stale)).deactivated_at = app.state.container.clock.now()
    async with tx(app) as s:
        svc = PeopleService(
            SqlPeopleRepository(s),
            clock=app.state.container.clock,
            audit=SqlAuditLog(s),
            mailer=app.state.container.mailer,
            public_url="http://testserver",
            email_enabled=False,
        )
        actor = Principal(id=stale, email=None, name="Stale", image=None, role="admin")
        with pytest.raises(Conflict, match="There must be at least one admin"):
            await svc.set_role(actor, household.scope(stale), sole, "member")
        # Keeping (or giving) admin is always fine.
        await svc.set_role(actor, household.scope(stale), sole, "admin")
    async with tx(app) as s:
        assert (await s.get(UserRow, sole)).role == "admin"


async def test_set_member_email(app, household):
    _, c = await _admin(household)
    other_admin = await household.person("Olive", "admin")
    tracked = (await c.post("/api/v1/people", json={"name": "Tiny"})).json()["id"]
    taken = await household.person("Taken", email="taken@example.com")

    async def set_email(uid: str, email: str):
        return await c.put(f"/api/v1/people/{uid}/email", json={"email": email})

    r = await set_email(other_admin, "o@example.com")
    assert r.status_code == 403 and r.json()["message"] == "Can't change an admin's email here"
    r = await set_email(tracked, "TAKEN@example.com")
    assert r.status_code == 409 and r.json()["message"] == "Another member already uses that email"
    assert (await set_email(tracked, "bad")).status_code == 422
    assert (await set_email(tracked, " Tiny@Example.com ")).status_code == 200
    # Setting your own current address again is not a clash.
    assert (await set_email(taken, "taken@example.com")).status_code == 200
    async with tx(app) as s:
        assert (await s.get(UserRow, tracked)).email == "tiny@example.com"
    assert len(await _audit(app, "member.email_set")) == 2
    await c.aclose()


# ---------------------------------------------------------------- teams


async def _team(app, name: str, scope_tenant: str = TENANT) -> str:
    async with tx(app) as s:
        row = TeamRow(name=name, tenant_id=scope_tenant, persona_id=PERSONA)
        s.add(row)
        await s.flush()
        return row.id


async def test_teams_members_and_assignees(app, household):
    admin, c = await _admin(household)
    zoe = await household.person("Zoe")
    abe = await household.person("Abe")
    gone = await household.person("Gone")

    r = await c.post("/api/v1/teams", json={"name": "  Yard Crew "})
    assert r.status_code == 201
    yard = r.json()["id"]
    inside = (await c.post("/api/v1/teams", json={"name": "Inside"})).json()["id"]
    for bad, msg in (("", "Team name is required"), ("x" * 101, "Team name is too long")):
        r = await c.post("/api/v1/teams", json={"name": bad})
        assert r.status_code == 422 and r.json()["message"] == msg

    for uid in (zoe, abe, gone, zoe):  # adding twice is harmless
        assert (await c.put(f"/api/v1/teams/{yard}/members/{uid}")).status_code == 200
    assert (await c.put(f"/api/v1/teams/{yard}/members/nobody")).status_code == 404
    assert (await c.put(f"/api/v1/teams/nope/members/{zoe}")).status_code == 404
    async with tx(app) as s:
        (await s.get(UserRow, gone)).deactivated_at = app.state.container.clock.now()

    teams = (await c.get("/api/v1/teams")).json()
    assert [t["name"] for t in teams] == ["Inside", "Yard Crew"]
    assert [m["name"] for m in teams[1]["members"]] == ["Abe", "Gone", "Zoe"]
    # The split picker only offers active members.
    members = (await c.get(f"/api/v1/teams/{yard}/members")).json()
    assert [m["name"] for m in members] == ["Abe", "Zoe"]

    assignees = (await c.get("/api/v1/people/assignees")).json()
    assert {u["id"] for u in assignees["users"]} == {admin, zoe, abe}
    assert assignees["teams"] == [
        {"id": inside, "name": "Inside", "memberCount": 0},
        {"id": yard, "name": "Yard Crew", "memberCount": 3},
    ]

    assert (await c.delete(f"/api/v1/teams/{yard}/members/{abe}")).status_code == 200
    teams = (await c.get("/api/v1/teams")).json()
    assert [m["name"] for m in teams[1]["members"]] == ["Gone", "Zoe"]
    added = await _audit(app, "team.member_added")
    assert len(added) == 4 and added[0].meta == {"userId": zoe}
    assert len(await _audit(app, "team.member_removed")) == 1
    assert (await _audit(app, "team.created"))[0].meta == {"name": "Yard Crew"}
    await c.aclose()


async def test_teams_are_tenant_scoped(app, household):
    _, c = await _admin(household)
    elsewhere = await _team(app, "Elsewhere", scope_tenant=OTHER_TENANT)
    assert (await c.get("/api/v1/teams")).json() == []
    assert (await c.get(f"/api/v1/teams/{elsewhere}/members")).status_code == 404
    assert (await c.delete(f"/api/v1/teams/{elsewhere}")).status_code == 404
    await c.aclose()


async def _task(s, scope, list_id: str, created_by: str, **fields) -> str:
    row = TaskRow(
        list_id=list_id,
        title=fields.pop("title", "Job"),
        created_by=created_by,
        tenant_id=scope.tenant_id,
        persona_id=scope.persona_id,
        **fields,
    )
    s.add(row)
    await s.flush()
    return row.id


async def test_team_delete_guards(app, household):
    admin, c = await _admin(household)
    scope = household.scope(admin)
    kid = await household.person("Kid")
    team = (await c.post("/api/v1/teams", json={"name": "Kids"})).json()["id"]
    await c.put(f"/api/v1/teams/{team}/members/{kid}")
    async with tx(app) as s:
        master = await ensure_master_list(s, scope, admin)
        team_list = await ensure_team_list(s, scope, team, "Kids")
        live = await _task(s, scope, master, admin, status="assigned", assigned_team_id=team)
        # The team's own copy; it goes with the team's list.
        copy = await _task(s, scope, team_list, admin, status="assigned", assigned_team_id=team)

    r = await c.delete(f"/api/v1/teams/{team}")
    assert r.status_code == 409
    assert r.json()["message"] == "This team still has assigned tasks — unassign them first"

    async with tx(app) as s:
        (await s.get(TaskRow, live)).status = "paid"
        (await s.get(TaskRow, copy)).status = "paid"
    r = await c.delete(f"/api/v1/teams/{team}")
    # A paid job on the master list still names the team (and the old app's
    # Postgres refused the delete); now the reason is spelled out.
    assert r.status_code == 409
    assert r.json()["message"] == "This team has finished work on record, so it can't be deleted"

    async with tx(app) as s:
        (await s.get(TaskRow, live)).assigned_team_id = None
    assert (await c.delete(f"/api/v1/teams/{team}")).status_code == 200
    async with tx(app) as s:
        assert await s.get(TeamRow, team) is None
        assert (
            await s.execute(select(TeamMemberRow).where(TeamMemberRow.team_id == team))
        ).first() is None
        assert (await s.execute(select(ListRow).where(ListRow.team_id == team))).first() is None
    assert len(await _audit(app, "team.deleted")) == 1
    assert (await c.delete(f"/api/v1/teams/{team}")).status_code == 404
    await c.aclose()


async def test_work_days_naming_a_team_block_its_delete(app, household):
    admin, c = await _admin(household)
    team = (await c.post("/api/v1/teams", json={"name": "Crew"})).json()["id"]
    async with tx(app) as s:
        s.add(
            WorkBlockRow(
                owner_id=admin,
                assignee_team_id=team,
                date=app.state.container.clock.today(),
                tenant_id=TENANT,
                persona_id=PERSONA,
            )
        )
    assert (await c.delete(f"/api/v1/teams/{team}")).status_code == 409
    await c.aclose()


async def test_captain_placements(app, household):
    admin = await household.person("Ada", "admin")
    cap = await household.person("Cap", "captain")
    mate = await household.person("Mate")
    benched = await household.person("Benched")
    stranger = await household.person("Stranger")
    async with tx(app) as s:
        t1 = TeamRow(name="B Team", tenant_id=TENANT, persona_id=PERSONA)
        t2 = TeamRow(name="A Team", tenant_id=TENANT, persona_id=PERSONA)
        t3 = TeamRow(name="Not Mine", tenant_id=TENANT, persona_id=PERSONA)
        s.add_all([t1, t2, t3])
        await s.flush()
        s.add_all(
            [
                TeamMemberRow(team_id=t1.id, user_id=cap),
                TeamMemberRow(team_id=t1.id, user_id=mate),
                TeamMemberRow(team_id=t2.id, user_id=cap),
                TeamMemberRow(team_id=t2.id, user_id=benched),
                TeamMemberRow(team_id=t3.id, user_id=stranger),
            ]
        )
        (await s.get(UserRow, benched)).deactivated_at = app.state.container.clock.now()

    c = await household.client_for(cap)
    got = (await c.get(f"/api/v1/people/{cap}/placements")).json()
    # You first, then active teammates by name; your teams by name, never beyond.
    assert [u["name"] for u in got["users"]] == ["Cap", "Mate"]
    assert [t["name"] for t in got["teams"]] == ["A Team", "B Team"]
    assert all(t["memberCount"] == 0 for t in got["teams"])
    assert (await c.get(f"/api/v1/people/{mate}/placements")).status_code == 403
    await c.aclose()

    a = await household.client_for(admin)
    assert (await a.get(f"/api/v1/people/{cap}/placements")).status_code == 200
    await a.aclose()


# ---------------------------------------------------------------- invites


async def test_create_invite(app, household):
    admin, c = await _admin(household)
    clock = app.state.container.clock
    r = await c.post(
        "/api/v1/invites",
        json={
            "name": " Kit ",
            "email": " Kit@Example.com",
            "phone": "+1 (555) 123-4567",
            "paymentMethod": "venmo",
            "paymentHandle": "@kit",
        },
    )
    assert r.status_code == 201
    body = r.json()
    token = body["acceptUrl"].rsplit("/", 1)[1]
    assert body["acceptUrl"] == f"http://testserver/invite/{token}"
    # 24 random bytes, base64url, no padding.
    assert re.fullmatch(r"[A-Za-z0-9_-]{32}", token)
    assert body["smsBody"] == (
        f"Ada invited you to Stax — track your jobs and get paid: {body['acceptUrl']}"
    )
    assert body["invite"]["status"] == "pending" and body["invite"]["emailSent"] is True
    assert body["invite"]["email"] == "kit@example.com" and body["invite"]["role"] == "member"
    assert body["invite"]["expiresAt"] == (clock.now() + timedelta(days=7)).isoformat()

    mail = app.state.container.mailer.sent[-1]
    assert mail["to"] == "kit@example.com" and mail["subject"] == "Ada invited you to Stax"
    assert body["acceptUrl"] in mail["html"]

    async with tx(app) as s:
        row = await s.get(InviteRow, body["invite"]["id"])
        assert row.payment_method == "venmo" and row.payment_handle == "@kit"
        assert row.phone == "+1 (555) 123-4567" and row.invited_by == admin
    (audit,) = await _audit(app, "invite.created")
    assert audit.entity_id == body["invite"]["id"]
    assert audit.meta == {
        "name": "Kit",
        "email": "kit@example.com",
        "phone": "+1 (555) 123-4567",
        "emailSent": True,
    }
    assert token not in str(audit.meta)

    # Phone only: no email goes out.
    before = len(app.state.container.mailer.sent)
    r = await c.post("/api/v1/invites", json={"name": "Text Only", "phone": "5551234567"})
    assert r.status_code == 201 and r.json()["invite"]["emailSent"] is False
    assert len(app.state.container.mailer.sent) == before
    await c.aclose()


async def test_invite_validation(app, household):
    _, c = await _admin(household)
    for bad, msg in (
        ({"name": "Kit"}, "Provide at least an email or a phone number"),
        ({"name": "Kit", "email": "", "phone": ""}, "Provide at least an email or a phone number"),
        ({"name": "", "email": "k@example.com"}, "Name is required"),
        ({"name": "Kit", "email": "nope"}, "Enter a valid email"),
        ({"name": "Kit", "phone": "12345"}, "Invalid phone number"),
        ({"name": "Kit", "phone": "abc-defg-hij"}, "Invalid phone number"),
        ({"name": "Kit", "phone": "5551234567", "paymentMethod": "gold"}, "Invalid payment method"),
        (
            {"name": "Kit", "phone": "5551234567", "paymentHandle": "x" * 121},
            "Payment handle is too long",
        ),
    ):
        r = await c.post("/api/v1/invites", json=bad)
        assert r.status_code == 422, bad
        assert r.json()["message"] == msg
    assert (await c.get("/api/v1/invites")).json() == {"invites": []}
    await c.aclose()


async def test_invite_list_statuses_expiry_and_revoke(app, household):
    _, c = await _admin(household)
    clock = app.state.container.clock
    first = (
        await c.post("/api/v1/invites", json={"name": "Old", "email": "old@example.com"})
    ).json()
    clock.at += timedelta(days=6)
    second = (
        await c.post("/api/v1/invites", json={"name": "New", "email": "new@example.com"})
    ).json()
    clock.at += timedelta(days=2)  # the first is now 8 days old

    listed = (await c.get("/api/v1/invites")).json()["invites"]
    assert [i["name"] for i in listed] == ["New", "Old"]
    assert listed[0]["status"] == "pending" and listed[0]["acceptUrl"] == second["acceptUrl"]
    assert listed[1]["status"] == "expired" and listed[1]["acceptUrl"] is None
    old_token = first["acceptUrl"].rsplit("/", 1)[1]
    async with client(app) as anon:
        assert (await anon.get(f"/api/v1/auth/invite/{old_token}")).json()["status"] == "expired"

    # The new one is accepted by signing in with its link.
    new_token = second["acceptUrl"].rsplit("/", 1)[1]
    async with client(app) as visitor:
        await visitor.post(
            "/api/v1/auth/magic-link", data={"email": "new@example.com", "invite": new_token}
        )
        token = re.search(r"token=([0-9a-f]{64})", app.state.container.mailer.sent[-1]["html"])[1]
        visitor.cookies.set("stax_invite", new_token)
        await visitor.post("/api/v1/auth/magic-link/consume", data={"token": token})
        assert (await visitor.get("/api/v1/auth/me")).json()["name"] == "New"
    listed = (await c.get("/api/v1/invites")).json()["invites"]
    assert listed[0]["status"] == "accepted" and listed[0]["acceptUrl"] is None
    assert listed[0]["acceptedAt"] is not None

    r = await c.delete(f"/api/v1/invites/{second['invite']['id']}")
    assert r.status_code == 409 and r.json()["message"] == "That invite was already accepted"

    third = (await c.post("/api/v1/invites", json={"name": "Maybe", "phone": "5551234567"})).json()
    assert (await c.delete(f"/api/v1/invites/{third['invite']['id']}")).status_code == 200
    third_token = third["acceptUrl"].rsplit("/", 1)[1]
    async with client(app) as anon:
        assert (await anon.get(f"/api/v1/auth/invite/{third_token}")).json()["status"] == "invalid"
    assert (await c.delete(f"/api/v1/invites/{third['invite']['id']}")).status_code == 404
    (revoked,) = await _audit(app, "invite.revoked")
    assert revoked.meta == {"name": "Maybe"}
    await c.aclose()


async def test_invites_from_another_tenant_are_invisible(app, household):
    admin, c = await _admin(household)
    async with tx(app) as s:
        row = InviteRow(
            name="Elsewhere",
            email="e@example.com",
            token="t-elsewhere",
            invited_by=admin,
            expires_at=app.state.container.clock.now() + timedelta(days=7),
            tenant_id=OTHER_TENANT,
            persona_id=PERSONA,
        )
        s.add(row)
        await s.flush()
        other_id = row.id
    assert (await c.get("/api/v1/invites")).json() == {"invites": []}
    assert (await c.delete(f"/api/v1/invites/{other_id}")).status_code == 404
    await c.aclose()


# ---------------------------------------------------------------- badge


async def test_badge_counts(app, household):
    admin = await household.person("Ada", "admin")
    worker = await household.person("Wes")
    other = await household.person("Ola")
    scope = household.scope(admin)
    async with tx(app) as s:
        team = TeamRow(name="Crew", tenant_id=TENANT, persona_id=PERSONA)
        s.add(team)
        await s.flush()
        s.add(TeamMemberRow(team_id=team.id, user_id=worker))
        master = await ensure_master_list(s, scope, admin)
        src = await _task(s, scope, master, admin, status="assigned", assigned_to_user_id=worker)
        # Counted for Wes: unstarted copies assigned to him or his team.
        mine = await _task(
            s,
            scope,
            master,
            admin,
            status="assigned",
            assigned_to_user_id=worker,
            source_task_id=src,
        )
        await _task(
            s,
            scope,
            master,
            admin,
            status="assigned",
            assigned_team_id=team.id,
            source_task_id=src,
        )
        # Not counted: started, deleted, someone else's, another household's.
        await _task(
            s,
            scope,
            master,
            admin,
            status="in_progress",
            assigned_to_user_id=worker,
            source_task_id=src,
        )
        await _task(
            s,
            scope,
            master,
            admin,
            status="assigned",
            assigned_to_user_id=worker,
            source_task_id=src,
            deleted_at=app.state.container.clock.now(),
        )
        theirs = await _task(
            s,
            scope,
            master,
            admin,
            status="assigned",
            assigned_to_user_id=other,
            source_task_id=src,
        )
        s.add(
            TaskRow(
                list_id=master,
                title="x",
                created_by=admin,
                status="assigned",
                assigned_to_user_id=worker,
                source_task_id=src,
                tenant_id=OTHER_TENANT,
                persona_id=PERSONA,
            )
        )
        # Admin: finished master rows wait for review; copies don't count.
        await _task(s, scope, master, admin, status="done")
        await _task(s, scope, master, admin, status="done", source_task_id=src)
        await _task(
            s, scope, master, admin, status="done", deleted_at=app.state.container.clock.now()
        )

        def comment(task_id: str, author: str, read: bool = False) -> TaskCommentRow:
            return TaskCommentRow(
                task_id=task_id,
                author_id=author,
                body="hi",
                read_at=app.state.container.clock.now() if read else None,
                tenant_id=TENANT,
                persona_id=PERSONA,
            )

        s.add_all(
            [
                comment(mine, admin),  # unread, for Wes
                comment(mine, admin, read=True),
                comment(mine, worker),  # his own: never unread for him; for the admin, yes
                comment(theirs, other),  # unread for the admin, not Wes's job
            ]
        )

    w = await household.client_for(worker)
    assert (await w.get("/api/v1/badge")).json() == {"count": 3, "newJobs": 2, "unread": 1}
    await w.aclose()
    a = await household.client_for(admin)
    assert (await a.get("/api/v1/badge")).json() == {"count": 3, "newJobs": 1, "unread": 2}
    await a.aclose()


# ---------------------------------------------------------------- push


async def test_push_subscribe_and_unsubscribe(app, household):
    me = await household.person("Me")
    you = await household.person("You")
    c = await household.client_for(me)
    endpoint = "https://push.example.com/send/abc?x=1"
    sub = {"endpoint": endpoint, "keys": {"p256dh": "p1", "auth": "a1"}}

    # Not configured here: the browser is told there is no key.
    assert (await c.get("/api/v1/push/subscribe")).json() == {"publicKey": None}
    assert (await c.post("/api/v1/push/subscribe", json={"subscription": sub})).status_code == 200
    sub["keys"] = {"p256dh": "p2", "auth": "a2"}
    assert (await c.post("/api/v1/push/subscribe", json={"subscription": sub})).status_code == 200
    async with tx(app) as s:
        rows = list((await s.execute(select(PushSubRow))).scalars())
        assert len(rows) == 1
        assert (rows[0].endpoint, rows[0].keys_p256dh, rows[0].user_id) == (endpoint, "p2", me)

    for bad in (
        {"subscription": {"endpoint": "not a url", "keys": {"p256dh": "p", "auth": "a"}}},
        {"subscription": {"endpoint": endpoint, "keys": {"p256dh": "", "auth": "a"}}},
        {},
    ):
        assert (await c.post("/api/v1/push/subscribe", json=bad)).status_code == 422

    # Someone else can't remove my subscription.
    y = await household.client_for(you)
    r = await y.request("DELETE", "/api/v1/push/subscribe", json={"endpoint": endpoint})
    assert r.status_code == 200
    async with tx(app) as s:
        assert len(list((await s.execute(select(PushSubRow))).scalars())) == 1
    await y.aclose()

    r = await c.request("DELETE", "/api/v1/push/subscribe", json={"endpoint": endpoint})
    assert r.status_code == 200
    async with tx(app) as s:
        assert (await s.execute(select(PushSubRow))).first() is None
    await c.aclose()


async def test_push_public_key_when_configured(database_url):
    application = create_app(
        make_settings(
            database_url,
            vapid_public_key="BPublic",
            vapid_private_key="private",
            vapid_subject="mailto:admin@example.com",
        ),
        clock=FixedClock(),
        mailer=LogMailer(),
        notifier=LogNotifier(),
    )
    async with client(application) as anon:
        assert (await anon.get("/api/v1/push/subscribe")).json() == {"publicKey": "BPublic"}
    await application.state.container.close()
