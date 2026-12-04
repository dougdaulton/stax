"""The Settings AI-key card: AES-256-GCM compatible with the old lib/crypto.ts, env wins,
admin only, and the key never comes back out of the API."""

from __future__ import annotations

import pytest

from app.adapters.sql.tables import AuditLogRow, SettingRow
from app.domain.ai_settings import ANTHROPIC_KEY_SETTING, MODEL_SETTING
from app.domain.secrets import SecretBox, SecretError, derive_key

from .conftest import client, make_settings, tx

pytestmark = pytest.mark.anyio

PLAIN = "sk-ant-test-0123456789"
HEX_KEY = "00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff"
# Made with lib/crypto.ts's encryptSecret under Node (see test_ts_fixtures_decrypt):
#   AUTH_SECRET=test, ENCRYPTION_KEY=<HEX_KEY>, ENCRYPTION_KEY="correct horse battery staple".
TS_AUTH_SECRET = "Y9ka2EZD5H9/Iyj5:BIl7QtzgEdJKuaSyHDAKrQ==:Pt9du/yY7PGlsXGNJD0Kcf3bMcjq8Q=="
TS_HEX_KEY = "WcKWoHNBC/46o+ga:/NQ7dysSwoRkNCn58+T24g==:Gqf76K6k6c/cTZ9PHOFRaXkeN6QqnA=="
TS_PASSPHRASE = "cubE7LKqJ8ilSCfS:/he3o0i44DszbAAMW4NbZw==:806UDovHajipMXo3+T4/0aVMbUIp/Q=="


def test_round_trip_and_format():
    box = SecretBox.from_env(None, "test")
    assert box is not None
    payload = box.encrypt(PLAIN)
    iv, tag, data = payload.split(":")
    import base64

    assert len(base64.b64decode(iv)) == 12 and len(base64.b64decode(tag)) == 16
    assert box.decrypt(payload) == PLAIN
    # A fresh IV each time.
    assert box.encrypt(PLAIN) != payload


def test_ts_fixtures_decrypt():
    """Keys saved by the Next.js app still decrypt after the move."""
    assert SecretBox.from_env(None, "test").decrypt(TS_AUTH_SECRET) == PLAIN  # type: ignore[union-attr]
    assert SecretBox.from_env(HEX_KEY, "ignored").decrypt(TS_HEX_KEY) == PLAIN  # type: ignore[union-attr]
    box = SecretBox.from_env("correct horse battery staple", None)
    assert box is not None and box.decrypt(TS_PASSPHRASE) == PLAIN


def test_key_derivation_order_and_failures():
    # ENCRYPTION_KEY wins over AUTH_SECRET; 64 hex chars are used raw.
    assert derive_key(HEX_KEY, "x") == bytes.fromhex(HEX_KEY)
    assert derive_key(None, None) is None
    assert SecretBox.from_env(None, None) is None
    wrong = SecretBox.from_env(None, "another-secret")
    assert wrong is not None
    with pytest.raises(SecretError):
        wrong.decrypt(TS_AUTH_SECRET)
    box = SecretBox.from_env(None, "test")
    assert box is not None
    for bad in ("", "abc", "a:b", "::", "!!:??:##"):
        with pytest.raises(SecretError):
            box.decrypt(bad)
    iv, tag, data = TS_AUTH_SECRET.split(":")
    tampered = ":".join([iv, tag, "A" + data[1:]])
    with pytest.raises(SecretError):
        box.decrypt(tampered)


async def test_admin_saves_status_and_clears(app, household):
    admin = await household.person("Ada", "admin")
    member = await household.person("Max", "member")
    async with await household.client_for(admin) as c:
        status = (await c.get("/api/v1/settings/ai")).json()
        assert status == {"source": "none", "model": "claude-sonnet-4-6", "canStoreInApp": True}
        assert (await c.get("/api/v1/settings/ai/configured")).json() == {"configured": False}

        r = await c.put("/api/v1/settings/ai", json={"key": "  short "})
        assert r.status_code == 422 and r.json()["message"] == "That key looks too short"
        r = await c.put("/api/v1/settings/ai", json={"key": "x" * 501})
        assert r.json()["message"] == "That key looks too long"

        r = await c.put("/api/v1/settings/ai", json={"key": f"  {PLAIN} ", "model": "claude-x"})
        assert r.status_code == 200
        status = (await c.get("/api/v1/settings/ai")).json()
        assert status == {"source": "app", "model": "claude-x", "canStoreInApp": True}
        assert PLAIN not in str(status)
        assert (await c.get("/api/v1/settings/ai/configured")).json() == {"configured": True}
        assert (await c.get("/api/v1/auth/me")).json()["assistantEnabled"] is True

    async with tx(app) as s:
        stored = (await s.get(SettingRow, ANTHROPIC_KEY_SETTING)).value
        assert PLAIN not in stored
        # The TS algorithm under the same AUTH_SECRET reads it back.
        assert SecretBox.from_env(None, "test").decrypt(stored) == PLAIN  # type: ignore[union-attr]
        assert (await s.get(SettingRow, MODEL_SETTING)).value == "claude-x"
        actions = [a.action for a in (await s.execute(_audit())).scalars()]
        assert actions == ["ai.key_saved"]
        for a in (await s.execute(_audit())).scalars():
            assert a.meta is None

    async with await household.client_for(member) as c:
        assert (await c.get("/api/v1/settings/ai")).status_code == 403
        assert (await c.put("/api/v1/settings/ai", json={"key": PLAIN})).status_code == 403
        assert (await c.delete("/api/v1/settings/ai")).status_code == 403

    async with await household.client_for(admin) as c:
        assert (await c.delete("/api/v1/settings/ai")).status_code == 200
        assert (await c.get("/api/v1/settings/ai")).json()["source"] == "none"
        assert (await c.get("/api/v1/settings/ai/configured")).json() == {"configured": False}


async def test_env_key_wins_and_rotated_secret_is_not_configured(database_url, tmp_path):
    from app.adapters.standalone.notify import LogNotifier
    from app.api import create_app
    from app.domain.clock import FixedClock

    from .conftest import Household

    # A key saved under another AUTH_SECRET (rotated) doesn't decrypt: not configured.
    other = SecretBox.from_env(None, "old-secret")
    assert other is not None
    app = create_app(
        make_settings(database_url, anthropic_api_key=None),
        clock=FixedClock(),
        notifier=LogNotifier(),
    )
    try:
        async with tx(app) as s:
            s.add(SettingRow(key=ANTHROPIC_KEY_SETTING, value=other.encrypt(PLAIN)))
        h = Household(app)
        admin = await h.person("Ada", "admin")
        async with await h.client_for(admin) as c:
            assert (await c.get("/api/v1/settings/ai")).json()["source"] == "app"
            assert (await c.get("/api/v1/settings/ai/configured")).json() == {"configured": False}
    finally:
        await app.state.container.close()

    env_app = create_app(
        make_settings(database_url, anthropic_api_key="sk-env", anthropic_model="claude-env"),
        clock=FixedClock(),
        notifier=LogNotifier(),
    )
    try:
        h = Household(env_app)
        admin = await h.person("Bea", "admin")
        async with await h.client_for(admin) as c:
            status = (await c.get("/api/v1/settings/ai")).json()
            assert status == {"source": "env", "model": "claude-env", "canStoreInApp": True}
            assert (await c.get("/api/v1/settings/ai/configured")).json() == {"configured": True}
    finally:
        await env_app.state.container.close()


async def test_signed_out_gets_401(app):
    async with client(app) as c:
        assert (await c.get("/api/v1/settings/ai/configured")).status_code == 401


def _audit():
    from sqlalchemy import select

    return select(AuditLogRow).where(AuditLogRow.entity == "settings")
