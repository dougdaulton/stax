"""The household's Anthropic key and model, managed on Settings by an admin.

The key is a Sane Connection (adapters/sql/connections.py), behind the
``KeyStore`` port: ``ANTHROPIC_API_KEY`` only fills it on first start. The key
itself never leaves the backend: the Settings screen only gets whether there is
one (app, none), whether one can be stored, and the model. The model stays an
instance setting (``ANTHROPIC_MODEL`` wins over it).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

from .clock import Clock
from .errors import AdminRequired, ValidationFailed
from .models import Principal, Scope
from .ports import AuditLog

# The old app's setting for its encrypted key (moved into the Connection on start).
ANTHROPIC_KEY_SETTING = "anthropic_api_key"
MODEL_SETTING = "anthropic_model"
DEFAULT_MODEL = "claude-sonnet-4-6"

KeySource = Literal["app", "none"]

NO_ENCRYPTION = (
    "Set CONNECTIONS_MASTER_KEY in the environment first so the key can be stored encrypted."
)


class SettingsStore(Protocol):
    """Instance settings (the ``settings`` table): plain key/value text."""

    async def get(self, key: str) -> str | None: ...

    async def put(self, key: str, value: str, at: datetime) -> None: ...

    async def delete(self, key: str) -> None: ...


class KeyStore(Protocol):
    """Where the household's Anthropic key is kept (a Sane Connection)."""

    def can_store(self) -> bool:
        """Whether a key can be stored (encryption is set up)."""
        ...

    async def exists(self) -> bool: ...

    async def get(self) -> str | None:
        """The key; None with none stored, or one that no longer decrypts."""
        ...

    async def put(self, api_key: str) -> None: ...

    async def delete(self) -> None: ...


@dataclass(frozen=True)
class AiKeyStatus:
    source: KeySource
    model: str
    can_store_in_app: bool


class AiConfig:
    def __init__(
        self,
        store: SettingsStore,
        keys: KeyStore,
        *,
        env_model: str | None,
        clock: Clock,
        audit: AuditLog,
    ) -> None:
        self.store = store
        self.keys = keys
        self.env_model = env_model
        self.clock = clock
        self.audit = audit

    # ---- reads (the assistant uses key() and model()) ----

    async def key(self) -> str | None:
        """The active key, or None."""
        return await self.keys.get()

    async def model(self) -> str:
        return self.env_model or await self.store.get(MODEL_SETTING) or DEFAULT_MODEL

    async def configured(self) -> bool:
        return bool(await self.key())

    async def status(self, user: Principal) -> AiKeyStatus:
        _admin(user)
        source: KeySource = "app" if await self.keys.exists() else "none"
        return AiKeyStatus(source, await self.model(), self.keys.can_store())

    # ---- writes (admin only) ----

    async def save(self, scope: Scope, user: Principal, raw_key: str, model: str | None) -> None:
        _admin(user)
        key = raw_key.strip()
        if len(key) < 8:
            raise ValidationFailed("That key looks too short", key="stax.error.ai_key_too_short")
        if len(key) > 500:
            raise ValidationFailed("That key looks too long", key="stax.error.ai_key_too_long")
        m = (model or "").strip()
        if len(m) > 100:
            raise ValidationFailed("Invalid model", key="stax.error.ai_model_invalid")
        if not self.keys.can_store():
            raise ValidationFailed(NO_ENCRYPTION, key="stax.error.ai_no_encryption")
        await self.keys.put(key)
        if m:
            await self.store.put(MODEL_SETTING, m, self.clock.now())
        await self.audit.record(scope, "ai.key_saved", "settings", None)

    async def clear(self, scope: Scope, user: Principal) -> None:
        _admin(user)
        await self.keys.delete()
        await self.audit.record(scope, "ai.key_cleared", "settings", None)


def _admin(user: Principal) -> None:
    if not user.is_admin:
        raise AdminRequired("Only an admin can do that", key="stax.error.admin_only")
