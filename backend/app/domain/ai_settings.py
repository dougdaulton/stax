"""The Anthropic key and model: from the environment, or saved (encrypted) on Settings.

The environment always wins, so a deploy-time key can't be silently replaced
from the UI. The key itself never leaves the backend: the Settings screen only
gets where it comes from (env, app, none) and the model.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

from .clock import Clock
from .errors import AdminRequired, ValidationFailed
from .models import Principal, Scope
from .ports import AuditLog
from .secrets import SecretBox, SecretError

log = logging.getLogger("stax.ai")

ANTHROPIC_KEY_SETTING = "anthropic_api_key"
MODEL_SETTING = "anthropic_model"
DEFAULT_MODEL = "claude-sonnet-4-6"

KeySource = Literal["env", "app", "none"]

NO_ENCRYPTION = "Set ENCRYPTION_KEY in the environment first so the key can be stored encrypted."


class SettingsStore(Protocol):
    """Instance settings (the ``settings`` table): plain key/value text."""

    async def get(self, key: str) -> str | None: ...

    async def put(self, key: str, value: str, at: datetime) -> None: ...

    async def delete(self, key: str) -> None: ...


@dataclass(frozen=True)
class AiKeyStatus:
    source: KeySource
    model: str
    can_store_in_app: bool


class AiConfig:
    def __init__(
        self,
        store: SettingsStore,
        box: SecretBox | None,
        *,
        env_key: str | None,
        env_model: str | None,
        clock: Clock,
        audit: AuditLog,
    ) -> None:
        self.store = store
        self.box = box
        self.env_key = env_key
        self.env_model = env_model
        self.clock = clock
        self.audit = audit

    # ---- reads (the assistant uses key() and model()) ----

    async def key(self) -> str | None:
        """The active key: env first, then the decrypted in-app value."""
        if self.env_key:
            return self.env_key
        stored = await self.store.get(ANTHROPIC_KEY_SETTING)
        if not stored or self.box is None:
            return None
        try:
            return self.box.decrypt(stored)
        except SecretError:
            # A rotated ENCRYPTION_KEY/AUTH_SECRET: the admin just re-enters the key.
            log.warning("stored Anthropic key does not decrypt with the current key")
            return None

    async def model(self) -> str:
        return self.env_model or await self.store.get(MODEL_SETTING) or DEFAULT_MODEL

    async def configured(self) -> bool:
        return bool(await self.key())

    async def status(self, user: Principal) -> AiKeyStatus:
        _admin(user)
        model = await self.model()
        can_store = self.box is not None
        if self.env_key:
            return AiKeyStatus("env", model, can_store)
        stored = await self.store.get(ANTHROPIC_KEY_SETTING)
        return AiKeyStatus("app" if stored else "none", model, can_store)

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
        if self.box is None:
            raise ValidationFailed(NO_ENCRYPTION, key="stax.error.ai_no_encryption")
        now = self.clock.now()
        await self.store.put(ANTHROPIC_KEY_SETTING, self.box.encrypt(key), now)
        if m:
            await self.store.put(MODEL_SETTING, m, now)
        await self.audit.record(scope, "ai.key_saved", "settings", None)

    async def clear(self, scope: Scope, user: Principal) -> None:
        _admin(user)
        await self.store.delete(ANTHROPIC_KEY_SETTING)
        await self.audit.record(scope, "ai.key_cleared", "settings", None)


def _admin(user: Principal) -> None:
    if not user.is_admin:
        raise AdminRequired("Only an admin can do that", key="stax.error.admin_only")
