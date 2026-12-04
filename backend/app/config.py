"""Settings, read from the environment (and .env in development).

Variable names are the ones the Next.js app already used, so an existing .env
keeps working. Sane would prefix app settings (``STAX_*``); see SANE.md.
"""

from __future__ import annotations

import re
from functools import lru_cache

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-change-me"


def asyncpg_url(url: str) -> str:
    """``postgres://`` and ``postgresql://`` as ``postgresql+asyncpg://``.

    The compose files and the old .env give the plain form; Stax and Sane talk to
    Postgres through asyncpg.
    """
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+asyncpg://" + url[len(prefix) :]
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://stax:stax@localhost:5432/stax"

    # Public origin of the site (the Next.js app, which proxies /api to us).
    auth_url: str = "http://localhost:3000"
    auth_secret: str = DEV_SECRET

    # Signs in as admin the first time; everyone else needs an invite.
    owner_email: str | None = None

    auth_google_id: str | None = None
    auth_google_secret: str | None = None
    # Kept at the path the Google OAuth client was registered with under Auth.js,
    # so the existing client works without a console change.
    google_redirect_path: str = "/api/auth/callback/google"

    resend_api_key: str | None = None
    email_from: str = "Stax <noreply@stax.team>"

    # AI assistant. An env key wins over the key an admin pastes in Settings.
    anthropic_api_key: str | None = None
    anthropic_model: str | None = None

    # Encrypts secrets at rest (the in-app Anthropic key). Falls back to AUTH_SECRET.
    encryption_key: str | None = None

    # Web Push. The subject is a contact URL push services can reach you at.
    vapid_public_key: str | None = None
    vapid_private_key: str | None = None
    vapid_subject: str | None = None

    # Optional: weather on work days (Open-Meteo, no key).
    stax_lat: float | None = None
    stax_lon: float | None = None

    # Optional: iMessage/SMS through a BlueBubbles server.
    bluebubbles_url: str | None = None
    bluebubbles_password: str | None = None
    bluebubbles_group_guid: str | None = None

    uploads_dir: str = "./uploads"

    # The household's time zone: decides what "today" and "overdue" mean.
    stax_timezone: str = "UTC"

    demo: bool = False
    # Demo only: the hour (household time, HH:MM) the demo goes back to its
    # starting data each night. Empty turns the nightly reset off.
    demo_reset_at: str = "04:00"

    # Tenancy. Standalone Stax is one household: one Sane group (a row in
    # sane.tenants, found or made by its slug) and one persona inside it.
    stax_group: str = "stax"
    stax_group_name: str = "Stax"
    stax_persona_id: str = "default"

    session_cookie_name: str = "sane_session"
    session_ttl_days: int = 30
    magic_link_minutes: int = 15
    # Sign-in email limits, per rolling window: per address (counted in the
    # database) and per client IP (counted in each worker's memory).
    magic_link_window_minutes: int = 15
    magic_link_max_per_email: int = 3
    magic_link_max_per_ip: int = 10

    http_user_agent: str = "Stax/0.3 (+https://stax.team)"

    @field_validator("stax_lat", "stax_lon", mode="before")
    @classmethod
    def _blank_float(cls, v: object) -> object:
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("database_url")
    @classmethod
    def _async_driver(cls, v: str) -> str:
        return asyncpg_url(v)

    @field_validator("demo_reset_at")
    @classmethod
    def _clock_time(cls, v: str) -> str:
        v = v.strip()
        if v and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v):
            raise ValueError("DEMO_RESET_AT must be HH:MM (24-hour) or empty")
        return v

    @field_validator("demo", mode="before")
    @classmethod
    def _flag(cls, v: object) -> bool:
        return str(v).strip().lower() in ("1", "true", "yes")

    @model_validator(mode="after")
    def _real_secret_on_https(self) -> Settings:
        # The dev default signs the OAuth state cookie; never serve it publicly.
        if self.cookie_secure and self.auth_secret == DEV_SECRET:
            raise ValueError("AUTH_SECRET must be set when AUTH_URL is https")
        return self

    @property
    def google_enabled(self) -> bool:
        return bool(self.auth_google_id and self.auth_google_secret)

    @property
    def email_enabled(self) -> bool:
        return bool(self.resend_api_key)

    @property
    def push_enabled(self) -> bool:
        return bool(self.vapid_public_key and self.vapid_private_key and self.vapid_subject)

    @property
    def cookie_secure(self) -> bool:
        return self.auth_url.startswith("https://")

    @property
    def public_url(self) -> str:
        return self.auth_url.rstrip("/")


@lru_cache
def get_settings() -> Settings:
    return Settings()
