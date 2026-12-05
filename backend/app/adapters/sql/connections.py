"""The Anthropic key as a Sane Connection.

The key the assistant calls Claude with lives in Sane's Connections store
(``sane.connections``), encrypted with ``CONNECTIONS_MASTER_KEY``, owned by the
app itself (owner ``app:stax``) as an ``llm-anthropic`` connection named
``anthropic``. It is the household's key, not one person's: Sane's own
``/api/v1/connections`` routes manage the signed-in user's connections only, so
admins see and replace it on Stax's Settings page (``/api/v1/settings/ai``).

* The assistant reads the key at call time (:class:`SqlAnthropicKey`), so a key
  saved or removed on Settings is used on the next message, with no restart.
* On startup, :func:`seed_from_env` fills the connection when there is none yet:
  from ``ANTHROPIC_API_KEY``, or else from the key the old app saved on Settings
  (``settings.anthropic_api_key``, AES-GCM under ``ENCRYPTION_KEY`` or
  ``AUTH_SECRET``), which is then removed. After that the connection is the key:
  the variable is not read again, and a key changed on Settings is not
  overwritten by a restart.

No key is ever logged or returned.
"""

from __future__ import annotations

import json
import logging

from pydantic import ValidationError
from sane_core.auth.models import User
from sane_core.config import get_settings as sane_settings
from sane_core.connections import crypto
from sane_core.connections import service as connections
from sane_core.connections.models import Connection, ConnectionType
from sane_core.connections.schemas import ConnectionCreate, ConnectionUpdate, LlmCredential
from sane_core.connections.service import ConnectionOwner
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.ai_settings import ANTHROPIC_KEY_SETTING
from ...domain.secrets import SecretBox, SecretError
from ...sane_env import APP_ID as DEFAULT_APP_ID
from .database import Database
from .tables import SettingRow

log = logging.getLogger("stax.connections")

ANTHROPIC = "anthropic"
ANTHROPIC_TYPE = ConnectionType.LLM_ANTHROPIC

# Why a key couldn't be read back: no master key, a rotated one, a bad payload.
UNREADABLE = (
    crypto.MasterKeyMissingError,
    crypto.CredentialTamperError,
    ValidationError,
    ValueError,
)


def app_owner() -> ConnectionOwner:
    """The app's own connections: ``app:<APP_ID>`` (``app:stax``)."""
    return ConnectionOwner.app(sane_settings().app_id or DEFAULT_APP_ID)


async def find_anthropic(s: AsyncSession) -> Connection | None:
    """The app's Anthropic connection, if there is one."""
    owner = app_owner()
    return await s.scalar(
        select(Connection).where(
            Connection.owner_kind == owner.kind.value,
            Connection.owner_id == owner.id,
            Connection.provider_type == ANTHROPIC_TYPE,
            Connection.name == ANTHROPIC,
        )
    )


def _reveal(connection: Connection) -> str:
    """Decrypt the connection's key. Raises on a bad ciphertext or payload."""
    payload = json.loads(crypto.decrypt(connection.encrypted_credentials, connection.key_version))
    return LlmCredential.model_validate(payload).api_key


def _credential(api_key: str) -> LlmCredential:
    return LlmCredential(type=ANTHROPIC_TYPE, api_key=api_key)


class SqlAnthropicKey:
    """The ``KeyStore`` port (domain/ai_settings.py) on the app's connection.

    ``actor`` is the signed-in admin's Sane account, so Sane's own audit log
    names who saved or removed the key.
    """

    def __init__(self, session: AsyncSession, actor: User | None) -> None:
        self.s = session
        self.actor = actor

    def can_store(self) -> bool:
        return crypto.is_configured()

    async def exists(self) -> bool:
        return await find_anthropic(self.s) is not None

    async def get(self) -> str | None:
        found = await find_anthropic(self.s)
        if found is None:
            return None
        try:
            return _reveal(found) or None
        except UNREADABLE as exc:
            # A rotated CONNECTIONS_MASTER_KEY: the admin saves the key again.
            log.warning("anthropic connection unreadable (%s)", type(exc).__name__)
            return None

    async def put(self, api_key: str) -> None:
        found = await find_anthropic(self.s)
        if found is None:
            await connections.create_connection(
                self.s,
                owner=app_owner(),
                payload=ConnectionCreate(name=ANTHROPIC, credentials=_credential(api_key)),
                actor=self.actor,
            )
        else:
            await connections.update_connection(
                self.s,
                owner=app_owner(),
                connection=found,
                payload=ConnectionUpdate(credentials=_credential(api_key)),
                actor=self.actor,
            )
        await self.s.flush()

    async def delete(self) -> None:
        found = await find_anthropic(self.s)
        if found is not None:
            await connections.delete_connection(
                self.s, owner=app_owner(), connection=found, actor=self.actor
            )
            await self.s.flush()


async def anthropic_configured(s: AsyncSession) -> bool:
    """Whether the household has an Anthropic key (without decrypting it)."""
    return await find_anthropic(s) is not None


async def _legacy_key(s: AsyncSession, box: SecretBox | None) -> tuple[SettingRow | None, str]:
    """The key the old app saved on Settings, decrypted; ``""`` when it doesn't decrypt."""
    row = await s.get(SettingRow, ANTHROPIC_KEY_SETTING)
    if row is None or not row.value or box is None:
        return row, ""
    try:
        return row, box.decrypt(row.value).strip()
    except SecretError:
        return row, ""


async def seed_anthropic(db: Database, env_key: str | None, box: SecretBox | None) -> str:
    """Fill the Anthropic connection if it has none yet.

    Returns ``"created"`` (from ``ANTHROPIC_API_KEY``), ``"moved"`` (the old
    Settings key, now removed from ``settings``), ``"exists"``, ``"differs"``
    (left as it is, though ``ANTHROPIC_API_KEY`` holds another key),
    ``"unreadable"`` (the old app saved a key, but without its ``AUTH_SECRET`` or
    ``ENCRYPTION_KEY`` it can't be read; it is left where it is), or
    ``"skipped"`` (nothing to store).
    """
    env_key = (env_key or "").strip()
    async with db.sessionmaker() as s:
        found = await find_anthropic(s)
        if found is not None:
            if not env_key:
                return "exists"
            try:
                same = _reveal(found) == env_key
            except UNREADABLE:
                same = False
            return "exists" if same else "differs"
        legacy_row, legacy = await _legacy_key(s, box)
        api_key = env_key or legacy
        if not api_key:
            return "unreadable" if legacy_row is not None and legacy_row.value else "skipped"
        try:
            await connections.create_connection(
                s,
                owner=app_owner(),
                payload=ConnectionCreate(name=ANTHROPIC, credentials=_credential(api_key)),
                actor=None,  # Sane itself ("system") in the audit log
            )
            if legacy_row is not None and api_key == legacy:
                await s.delete(legacy_row)
            await s.commit()
        except IntegrityError:
            # Another worker seeded it first.
            await s.rollback()
            return "exists"
    return "created" if env_key else "moved"


async def seed_from_env(db: Database, env_key: str | None, box: SecretBox | None) -> None:
    """Seed the Anthropic connection on startup. Never stops the API starting."""
    try:
        result = await seed_anthropic(db, env_key, box)
    except (SQLAlchemyError, OSError, crypto.MasterKeyMissingError):
        log.warning("anthropic connection seed failed (the API starts without it)")
        return
    if result == "created":
        log.info("anthropic connection seeded from ANTHROPIC_API_KEY")
    elif result == "moved":
        log.info("anthropic key moved from Settings into its connection")
    elif result == "unreadable":
        log.warning(
            "the old app saved an Anthropic key that can't be read without its "
            "AUTH_SECRET or ENCRYPTION_KEY; set that, or save the key again on Settings"
        )
    elif result == "differs":
        log.warning(
            "ANTHROPIC_API_KEY differs from the stored anthropic connection; the "
            "connection is used (change it on Settings)"
        )
