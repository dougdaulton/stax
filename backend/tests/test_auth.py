"""Signing in through Sane, and who gets into the household.

Sane signs people in (its emailed link here; Google goes the same way) and
holds the session. Stax decides who in the household that account is: the
owner, someone already there, or someone with an invite (by address, or by
the link's token held in a cookie). Everyone else is ``not_a_member``.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from sane_core.tenancy.models import Membership
from sqlalchemy import select

from app import sane_env
from app.adapters.sql.tables import InviteRow, UserRow

from .conftest import PERSONA, TENANT, client, email_sign_in, tx

pytestmark = pytest.mark.anyio


async def _invite(app, owner: str, token: str, **fields) -> None:
    async with tx(app) as s:
        s.add(
            InviteRow(
                token=token,
                invited_by=owner,
                expires_at=app.state.container.clock.now() + timedelta(days=7),
                tenant_id=TENANT,
                persona_id=PERSONA,
                **fields,
            )
        )


async def _membership_role(app, account_id: str) -> str | None:
    mine = (Membership.user_id == account_id, Membership.tenant_id == TENANT)
    async with tx(app) as s:
        row = await s.scalar(select(Membership).where(*mine))
        return row.role_key if row else None


async def test_health_envelope_and_sanes_sign_in_methods(app):
    async with client(app) as c:
        assert (await c.get("/api/v1/health")).json()["status"] == "ok"
        r = await c.get("/api/v1/me")
        assert r.status_code == 401
        body = r.json()
        assert body["error"] == "not_authenticated" and body["message"] and body["trace_id"]
        providers = (await c.get("/api/v1/auth/providers")).json()
        # Google and the emailed link only (sane_env): no passwords.
        assert providers["password"] is False and providers["magic_link"] is True
        assert providers["oauth"] == []
        assert (await c.post("/api/v1/auth/register", json={})).status_code in (404, 422)


async def test_owner_becomes_admin_with_a_sane_membership(app, outbox):
    async with client(app) as c:
        r = await email_sign_in(c, outbox, "Owner@Example.com")
        assert r.status_code == 200, r.text
        me = (await c.get("/api/v1/me")).json()
        assert me["role"] == "admin" and me["email"] == "owner@example.com"
        assert me["notifyPref"] == "email"
        # A link works once.
        token = outbox.token_for("owner@example.com")
        assert (await c.post("/api/v1/auth/magic-link/verify", json={"token": token})).is_error
    async with tx(app) as s:
        person = (await s.execute(select(UserRow))).scalar_one()
    assert person.account_id and person.email_verified is not None
    assert await _membership_role(app, person.account_id) == "admin"


async def test_a_stranger_has_an_account_but_not_a_place(app, outbox):
    async with client(app) as c:
        assert (await email_sign_in(c, outbox, "stranger@example.com")).status_code == 200
        r = await c.get("/api/v1/me")
        assert r.status_code == 403 and r.json()["error"] == "not_a_member"
        assert r.json()["message"] == "You need an invite to join Stax"
        assert (await c.get("/api/v1/tasks")).status_code == 403
    async with tx(app) as s:
        assert (await s.execute(select(UserRow))).first() is None


async def test_someone_already_in_the_household_is_linked_not_duplicated(app, household, outbox):
    kid = await household.person("Kid", "member", email="kid@example.com")
    async with client(app) as c:
        await email_sign_in(c, outbox, "KID@example.com")
        assert (await c.get("/api/v1/me")).json()["id"] == kid
    async with tx(app) as s:
        rows = (await s.execute(select(UserRow))).scalars().all()
    assert [r.id for r in rows] == [kid] and rows[0].account_id


async def test_invite_by_email_applies_role_and_details(app, household, outbox):
    owner = await household.person("Owner", "admin", email="owner@example.com")
    await _invite(
        app,
        owner,
        "t-kit",
        email="Kit@Example.com",
        name="Kit",
        phone="+15551234567",
        role="captain",
        payment_method="venmo",
        payment_handle="@kit",
    )
    async with client(app) as c:
        await email_sign_in(c, outbox, "kit@example.com")
        me = (await c.get("/api/v1/me")).json()
    assert me["role"] == "captain" and me["name"] == "Kit"
    assert me["paymentMethod"] == "venmo" and me["phone"] == "+15551234567"
    async with tx(app) as s:
        kit = await s.get(UserRow, me["id"])
    # The captain role is Stax's own role in Sane.
    assert await _membership_role(app, kit.account_id) == "stax.captain"


async def test_invite_link_lets_a_different_address_in(app, household, outbox):
    owner = await household.person("Owner", "admin", email="owner@example.com")
    await _invite(app, owner, "t-sam", email="sam@example.com", name="Sam")
    async with client(app) as c:
        preview = (await c.get("/api/v1/invite-links/t-sam")).json()
        assert preview == {
            "status": "pending",
            "name": "Sam",
            "email": "sam@example.com",
            "inviterName": "Owner",
        }
        assert (await c.get("/api/v1/invite-links/nope")).json()["status"] == "invalid"
        assert (await c.post("/api/v1/invite-links/nope/hold")).status_code == 404
        r = await c.post("/api/v1/invite-links/t-sam/hold")
        assert r.status_code == 204 and c.cookies["stax_invite"] == "t-sam"
        await email_sign_in(c, outbox, "sam.other@example.com")
        me = (await c.get("/api/v1/me")).json()
        assert me["name"] == "Sam" and me["email"] == "sam.other@example.com"
        preview = (await c.get("/api/v1/invite-links/t-sam")).json()
        assert preview == {"status": "accepted", "name": None, "email": None, "inviterName": None}


async def test_role_changes_reach_the_sane_membership(app, household):
    uid = await household.person("Pat", "member")
    c = await household.client_for(uid)
    assert (await c.get("/api/v1/me")).json()["role"] == "member"
    async with tx(app) as s:
        person = await s.get(UserRow, uid)
        person.role = "captain"
        account_id = person.account_id
    assert (await c.get("/api/v1/me")).json()["role"] == "captain"
    assert await _membership_role(app, account_id) == "stax.captain"
    await c.aclose()


async def test_deactivated_people_are_turned_away(app, household):
    uid = await household.person("Gone")
    c = await household.client_for(uid)
    assert (await c.get("/api/v1/me")).status_code == 200
    async with tx(app) as s:
        (await s.get(UserRow, uid)).deactivated_at = app.state.container.clock.now()
    r = await c.get("/api/v1/me")
    assert r.status_code == 403 and r.json()["error"] == "not_a_member"
    await c.aclose()


async def test_logout_is_sanes(app, household):
    uid = await household.person("Pat", "admin")
    c = await household.client_for(uid)
    token = c.cookies["sane_session"]
    assert (await c.post("/api/v1/auth/logout")).status_code == 204
    c.cookies.set("sane_session", token)  # replaying the old cookie must fail
    assert (await c.get("/api/v1/me")).status_code == 401
    await c.aclose()


def test_sane_settings_from_staxs_names():
    env = {
        "AUTH_GOOGLE_ID": "gid",
        "AUTH_GOOGLE_SECRET": "gsecret",
        "AUTH_URL": "https://stax.team/",
        "OWNER_EMAIL": "Owner@Example.com",
        "ENV": "production",
    }
    out = sane_env.sane_settings(env)
    assert out["AUTH_GOOGLE_ENABLED"] == "true" and out["AUTH_GOOGLE_CLIENT_ID"] == "gid"
    assert out["AUTH_PASSWORD_ENABLED"] == "false"
    # Production without Resend: no emailed links (they'd go nowhere).
    assert out["AUTH_MAGIC_LINK_ENABLED"] == "false"
    assert out["APP_BASE_URL"] == out["ALLOWED_ORIGINS"] == "https://stax.team"
    assert out["SIGNUP_MODE"] == "open" and out["APP_ID"] == "stax"

    listed = sane_env.sane_settings({**env, "SIGNUP": "allowlist", "ALLOWED_EMAILS": "a@x.com"})
    assert listed["SIGNUP_MODE"] == "allowlist"
    assert listed["SIGNUP_ALLOWED_EMAILS"] == "owner@example.com,a@x.com"

    demo = sane_env.sane_settings({**env, "DEMO": "1", "RESEND_API_KEY": "re_x"})
    assert demo["AUTH_GOOGLE_ENABLED"] == demo["AUTH_MAGIC_LINK_ENABLED"] == "false"

    with pytest.raises(ValueError):
        sane_env.sane_settings({"SIGNUP": "invite"})

    given = {"DATABASE_URL": "postgresql://u:p@db/stax", "SIGNUP_MODE": "invite_only"}
    sane_env.apply(given)
    assert given["DATABASE_URL"] == "postgresql+asyncpg://u:p@db/stax"
    assert given["SIGNUP_MODE"] == "invite_only"  # a Sane setting given on its own wins
