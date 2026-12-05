"""The Settings AI-key card: the key is a Sane Connection, admin only, and it never
comes back out of the API. ``ANTHROPIC_API_KEY``, or the key the old app saved
(AES-256-GCM, compatible with the old lib/crypto.ts), fills it on first start."""

from __future__ import annotations

import pytest
from sane_core.connections import crypto
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.adapters.sql import connections
from app.adapters.sql.connections import find_anthropic, seed_anthropic, seed_from_env
from app.adapters.sql.tables import AuditLogRow, SettingRow
from app.domain.ai_settings import ANTHROPIC_KEY_SETTING, MODEL_SETTING
from app.domain.secrets import SecretBox, SecretError, derive_key

from .conftest import client, tx

pytestmark = pytest.mark.anyio

PLAIN = "sk-ant-test-0123456789"
HEX_KEY = "00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff"
# Made with lib/crypto.ts's encryptSecret under Node (see test_ts_fixtures_decrypt):
#   AUTH_SECRET=test, ENCRYPTION_KEY=<HEX_KEY>, ENCRYPTION_KEY="correct horse battery staple".
TS_AUTH_SECRET = "Y9ka2EZD5H9/Iyj5:BIl7QtzgEdJKuaSyHDAKrQ==:Pt9du/yY7PGlsXGNJD0Kcf3bMcjq8Q=="
TS_HEX_KEY = "WcKWoHNBC/46o+ga:/NQ7dysSwoRkNCn58+T24g==:Gqf76K6k6c/cTZ9PHOFRaXkeN6QqnA=="
TS_PASSPHRASE = "cubE7LKqJ8ilSCfS:/he3o0i44DszbAAMW4NbZw==:806UDovHajipMXo3+T4/0aVMbUIp/Q=="


def test_https_needs_no_auth_secret(monkeypatch):
    # AUTH_SECRET only reads the old app's saved key; a site without one starts.
    from app.config import Settings

    monkeypatch.delenv("AUTH_SECRET", raising=False)

    s = Settings(_env_file=None, auth_url="https://stax.example")
    assert s.cookie_secure and s.auth_secret is None
    assert SecretBox.from_env(None, s.auth_secret) is None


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


async def _stored_key(app) -> str | None:
    async with tx(app) as s:
        found = await find_anthropic(s)
        if found is None:
            return None
        assert PLAIN not in found.encrypted_credentials
        assert found.owner_kind == "app" and found.owner_id == "stax"
        return connections._reveal(found)


async def _connection_count(app) -> int:
    from sane_core.connections.models import Connection

    async with tx(app) as s:
        return len((await s.execute(select(Connection))).scalars().all())


async def test_admin_saves_status_and_clears(app, household):
    admin = await household.person("Ada", "admin")
    member = await household.person("Max", "member")
    async with await household.client_for(admin) as c:
        status = (await c.get("/api/v1/settings/ai")).json()
        assert status == {"source": "none", "model": "claude-sonnet-4-6", "canStoreInApp": True}
        assert (await c.get("/api/v1/settings/ai/configured")).json() == {"configured": False}
        assert (await c.get("/api/v1/me")).json()["assistantEnabled"] is False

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
        assert (await c.get("/api/v1/me")).json()["assistantEnabled"] is True

        # Saving again replaces the key in the same connection.
        assert (await c.put("/api/v1/settings/ai", json={"key": PLAIN + "-2"})).status_code == 200

    assert await _stored_key(app) == PLAIN + "-2"
    assert await _connection_count(app) == 1
    async with tx(app) as s:
        # Nothing in Stax's own settings but the model.
        assert await s.get(SettingRow, ANTHROPIC_KEY_SETTING) is None
        assert (await s.get(SettingRow, MODEL_SETTING)).value == "claude-x"
        rows = (await s.execute(_audit())).scalars().all()
        assert [a.action for a in rows] == ["ai.key_saved", "ai.key_saved"]
        assert all(a.meta is None for a in rows)

    async with await household.client_for(member) as c:
        assert (await c.get("/api/v1/settings/ai")).status_code == 403
        assert (await c.put("/api/v1/settings/ai", json={"key": PLAIN})).status_code == 403
        assert (await c.delete("/api/v1/settings/ai")).status_code == 403

    async with await household.client_for(admin) as c:
        assert (await c.delete("/api/v1/settings/ai")).status_code == 200
        assert (await c.get("/api/v1/settings/ai")).json()["source"] == "none"
        assert (await c.get("/api/v1/settings/ai/configured")).json() == {"configured": False}
    assert await _connection_count(app) == 0


async def test_without_a_master_key_nothing_is_stored(app, household, monkeypatch):
    monkeypatch.setattr(crypto, "is_configured", lambda: False)
    admin = await household.person("Ada", "admin")
    async with await household.client_for(admin) as c:
        assert (await c.get("/api/v1/settings/ai")).json()["canStoreInApp"] is False
        r = await c.put("/api/v1/settings/ai", json={"key": PLAIN})
        assert r.status_code == 422
        assert r.json()["message"] == (
            "Set CONNECTIONS_MASTER_KEY in the environment first so the key can be stored "
            "encrypted."
        )
    assert await _connection_count(app) == 0


async def test_a_key_that_no_longer_decrypts_is_not_configured(app, household, monkeypatch):
    """A rotated CONNECTIONS_MASTER_KEY: the card shows a key, the assistant has none."""
    admin = await household.person("Ada", "admin")
    async with await household.client_for(admin) as c:
        await c.put("/api/v1/settings/ai", json={"key": PLAIN})

        def rotated(*_args, **_kw):
            raise crypto.CredentialTamperError("rotated")

        monkeypatch.setattr(crypto, "decrypt", rotated)
        assert (await c.get("/api/v1/settings/ai")).json()["source"] == "app"
        assert (await c.get("/api/v1/settings/ai/configured")).json() == {"configured": False}
        r = await c.get("/api/v1/assistant/conversations")
        assert r.status_code == 503 and r.json()["error"] == "not_configured"


async def test_anthropic_api_key_fills_the_connection_once(app):
    db = app.state.container.db
    assert await seed_anthropic(db, None, None) == "skipped"
    assert await seed_anthropic(db, "  sk-env-123456 ", None) == "created"
    assert await seed_anthropic(db, "sk-env-123456", None) == "exists"
    assert await seed_anthropic(db, None, None) == "exists"
    # A different key in the environment doesn't overwrite one saved since.
    assert await seed_anthropic(db, "sk-env-other", None) == "differs"
    assert await _stored_key(app) == "sk-env-123456"
    assert await _connection_count(app) == 1


async def test_the_old_settings_key_moves_into_the_connection(app):
    db = app.state.container.db
    box = SecretBox.from_env(None, "test")
    async with tx(app) as s:
        s.add(SettingRow(key=ANTHROPIC_KEY_SETTING, value=box.encrypt(PLAIN)))  # type: ignore[union-attr]

    # Under another secret, or with none, it doesn't decrypt: left where it is.
    assert await seed_anthropic(db, None, SecretBox.from_env(None, "other")) == "unreadable"
    assert await seed_anthropic(db, None, None) == "unreadable"
    async with tx(app) as s:
        assert await s.get(SettingRow, ANTHROPIC_KEY_SETTING) is not None

    assert await seed_anthropic(db, None, box) == "moved"
    assert await _stored_key(app) == PLAIN
    async with tx(app) as s:
        assert await s.get(SettingRow, ANTHROPIC_KEY_SETTING) is None


async def test_the_environment_wins_over_the_old_settings_key(app):
    db = app.state.container.db
    box = SecretBox.from_env(None, "test")
    async with tx(app) as s:
        s.add(SettingRow(key=ANTHROPIC_KEY_SETTING, value=box.encrypt(PLAIN)))  # type: ignore[union-attr]
    assert await seed_anthropic(db, "sk-env-123456", box) == "created"
    assert await _stored_key(app) == "sk-env-123456"


async def test_a_failed_seed_never_stops_startup(app, monkeypatch):
    async def broken(*_args, **_kw):
        raise SQLAlchemyError("down")

    logged: list[str] = []
    monkeypatch.setattr(connections, "seed_anthropic", broken)
    monkeypatch.setattr(connections.log, "warning", lambda msg, *a: logged.append(msg % a))
    await seed_from_env(app.state.container.db, "sk-env-123456", None)
    assert logged == ["anthropic connection seed failed (the API starts without it)"]


async def test_signed_out_gets_401(app):
    async with client(app) as c:
        assert (await c.get("/api/v1/settings/ai/configured")).status_code == 401


def _audit():
    return select(AuditLogRow).where(AuditLogRow.entity == "settings")
