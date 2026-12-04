"""Sign-in: the invite gate, magic links, invite links, sessions, the envelope."""

from __future__ import annotations

import re
from datetime import timedelta

import pytest

from app.adapters.sql.tables import InviteRow, UserRow

from .conftest import PERSONA, TENANT, client, tx

pytestmark = pytest.mark.anyio


async def _magic_link(app, c, email: str, **form) -> str | None:
    mailer = app.state.container.mailer
    before = len(mailer.sent)
    r = await c.post("/api/v1/auth/magic-link", data={"email": email, **form})
    assert r.status_code == 303
    if len(mailer.sent) == before:
        return None
    return re.search(r"token=([0-9a-f]{64})", mailer.sent[-1]["html"])[1]


async def _consume(c, token: str):
    return await c.post("/api/v1/auth/magic-link/consume", data={"token": token})


async def test_health_and_envelope(app):
    async with client(app) as c:
        assert (await c.get("/api/v1/health")).json()["status"] == "ok"
        r = await c.get("/api/v1/auth/me")
        assert r.status_code == 401
        body = r.json()
        assert body["error"] == "not_authenticated" and body["message"] and body["trace_id"]
        assert (await c.get("/api/v1/auth/providers")).json() == {
            "demo": False,
            "google": False,
            "email": False,
        }


async def test_owner_becomes_admin_and_strangers_get_no_mail(app):
    async with client(app) as c:
        assert await _magic_link(app, c, "stranger@example.com") is None
        token = await _magic_link(app, c, "Owner@Example.com")
        assert token
        r = await _consume(c, token)
        assert r.status_code == 303 and r.headers["location"] == "/dashboard"
        me = (await c.get("/api/v1/auth/me")).json()
        assert me["role"] == "admin" and me["email"] == "owner@example.com"
        assert me["notifyPref"] == "email"
        # A link works once.
        assert (await _consume(c, token)).headers["location"].startswith("/login?error=")


async def test_invite_by_email_applies_role_and_details(app, household):
    owner = await household.person("Owner", "admin", email="owner@example.com")
    clock = app.state.container.clock
    async with tx(app) as s:
        s.add(
            InviteRow(
                email="Kit@Example.com",
                name="Kit",
                phone="+15551234567",
                token="t-kit",
                role="captain",
                payment_method="venmo",
                payment_handle="@kit",
                invited_by=owner,
                expires_at=clock.now() + timedelta(days=7),
                tenant_id=TENANT,
                persona_id=PERSONA,
            )
        )
    async with client(app) as c:
        token = await _magic_link(app, c, "kit@example.com")
        await _consume(c, token)
        me = (await c.get("/api/v1/auth/me")).json()
    assert me["role"] == "captain" and me["name"] == "Kit"
    assert me["paymentMethod"] == "venmo" and me["phone"] == "+15551234567"


async def test_invite_link_lets_a_different_address_in(app, household):
    owner = await household.person("Owner", "admin", email="owner@example.com")
    clock = app.state.container.clock
    async with tx(app) as s:
        s.add(
            InviteRow(
                email="sam@example.com",
                name="Sam",
                token="t-sam",
                invited_by=owner,
                expires_at=clock.now() + timedelta(days=7),
                tenant_id=TENANT,
                persona_id=PERSONA,
            )
        )
    async with client(app) as c:
        preview = (await c.get("/api/v1/auth/invite/t-sam")).json()
        assert preview == {
            "status": "pending",
            "name": "Sam",
            "email": "sam@example.com",
            "inviterName": "Owner",
        }
        assert (await c.get("/api/v1/auth/invite/nope")).json()["status"] == "invalid"
        token = await _magic_link(app, c, "sam.other@example.com", invite="t-sam")
        assert token, "the invite token admits an address that isn't on the invite"
        r = await _consume(c, token)
        assert r.headers["location"] == "/dashboard"
        assert (await c.get("/api/v1/auth/me")).json()["name"] == "Sam"
        assert (await c.get("/api/v1/auth/invite/t-sam")).json()["status"] == "accepted"


async def test_deactivated_people_are_signed_out(app, household):
    uid = await household.person("Gone")
    c = await household.client_for(uid)
    assert (await c.get("/api/v1/auth/me")).status_code == 200
    async with tx(app) as s:
        (await s.get(UserRow, uid)).deactivated_at = app.state.container.clock.now()
    assert (await c.get("/api/v1/auth/me")).status_code == 401
    await c.aclose()


async def test_logout(app, household):
    uid = await household.person("Pat", "admin")
    c = await household.client_for(uid)
    r = await c.post("/api/v1/auth/logout")
    assert r.status_code == 303
    c.cookies.clear()
    assert (await c.get("/api/v1/auth/me")).status_code == 401
    await c.aclose()
