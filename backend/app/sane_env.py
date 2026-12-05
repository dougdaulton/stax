"""Stax's settings names, filled into sane-core's.

sane-core reads its own settings from the environment under its own names
(``AUTH_GOOGLE_CLIENT_ID``, ``SIGNUP_MODE``, ``ALLOWED_ORIGINS``, ...). Stax's
``.env`` and 1Password items keep Stax's names (``AUTH_GOOGLE_ID``,
``OWNER_EMAIL``, ``AUTH_URL``, ...), so an existing setup keeps working.
:func:`apply` fills each Sane setting from Stax's, and only where the Sane name
is unset or empty, so a Sane setting given on its own always wins.

It runs when the ``app`` package is first imported (``app/__init__.py``),
before anything builds Sane's settings: the API (``uvicorn app.main``), the
tests, and Sane's CLI through ``python -m app.cli``.

What it decides:

* Sign-in is Google and the emailed link only: no passwords, no Microsoft.
  Google is on when its client is set. The emailed link is sent through
  Resend when its key is set; without one it is printed to the API's log
  outside production and off in production. Neither is on for a demo site,
  which signs in with Stax's demo people (``/api/v1/demo``).
* Who may make a Sane account (Sane's sign-up gate), picked by ``SIGNUP``:

  * ``open`` (the default): anyone with a proved email (Google only passes a
    verified one; the emailed link proves the inbox). An account is not a
    place in the household: Stax still lets in only the owner, people already
    in the household, and people holding an invite (``AccessService.join``).
    Everyone else gets ``not_a_member``.
  * ``allowlist``: only ``OWNER_EMAIL`` and ``ALLOWED_EMAILS`` may make an
    account. An invite then works only for an address on that list.

  Either way ``OWNER_EMAIL`` becomes the household's admin on first sign-in.
* Sessions last 30 days, as Stax's own did.
* The app's id is ``stax`` (``APP_ID``): its own Connections are owned by
  ``app:stax``, and its own roles start with ``stax.`` (app/roles.py).
"""

from __future__ import annotations

import os
from collections.abc import Mapping, MutableMapping
from urllib.parse import urlsplit

DEFAULT_EMAIL_FROM = "Stax <noreply@stax.team>"
APP_ID = "stax"
SESSION_HOURS = 30 * 24
SIGNUP_CHOICES = ("open", "allowlist")


def _flag(value: str | None) -> bool:
    return (value or "").strip().lower() in ("1", "true", "yes")


def _emails(value: str | None) -> list[str]:
    return [e.strip().lower() for e in (value or "").split(",") if e.strip()]


def _origin(url: str) -> str:
    parts = urlsplit(url.strip())
    return f"{parts.scheme}://{parts.netloc}" if parts.scheme and parts.netloc else ""


def sane_settings(env: Mapping[str, str]) -> dict[str, str]:
    """The Sane settings Stax's own settings in ``env`` call for."""
    demo = _flag(env.get("DEMO"))
    google_id = env.get("AUTH_GOOGLE_CLIENT_ID") or env.get("AUTH_GOOGLE_ID") or ""
    google_secret = env.get("AUTH_GOOGLE_CLIENT_SECRET") or env.get("AUTH_GOOGLE_SECRET") or ""
    resend = bool(env.get("RESEND_API_KEY"))
    prod = (env.get("ENV") or "").strip().lower() == "production"

    out = {
        "AUTH_PASSWORD_ENABLED": "false",
        "AUTH_MICROSOFT_ENABLED": "false",
        "AUTH_GOOGLE_ENABLED": str(bool(google_id and google_secret and not demo)).lower(),
        "AUTH_MAGIC_LINK_ENABLED": str((resend or not prod) and not demo).lower(),
        "MAGIC_LINK_PROVIDER": "resend" if resend or prod else "console",
        "AUTH_GOOGLE_CLIENT_ID": google_id,
        "AUTH_GOOGLE_CLIENT_SECRET": google_secret,
        "EMAIL_FROM": DEFAULT_EMAIL_FROM,
        "APP_ID": APP_ID,
        "SESSION_EXPIRE_HOURS": str(SESSION_HOURS),
    }
    origin = _origin(env.get("AUTH_URL") or "")
    if origin:
        out["APP_BASE_URL"] = origin
        out["ALLOWED_ORIGINS"] = origin

    signup = (env.get("SIGNUP") or "open").strip().lower()
    if signup not in SIGNUP_CHOICES:
        msg = f"SIGNUP must be one of {', '.join(SIGNUP_CHOICES)}, not {signup!r}"
        raise ValueError(msg)
    if signup == "open":
        out["SIGNUP_MODE"] = "open"
    else:
        allowed = _emails(env.get("OWNER_EMAIL")) + _emails(env.get("ALLOWED_EMAILS"))
        out["SIGNUP_MODE"] = "allowlist" if allowed else "invite_only"
        if allowed:
            out["SIGNUP_ALLOWED_EMAILS"] = ",".join(dict.fromkeys(allowed))
    return {k: v for k, v in out.items() if v}


def async_database_url(url: str) -> str:
    """``DATABASE_URL`` with the asyncpg driver Sane opens it with.

    The compose files write ``postgresql://`` with no driver; Sane reads
    ``DATABASE_URL`` as given and SQLAlchemy would pick psycopg, which refuses
    the ``server_settings`` Sane's migrations pass. A URL that already names a
    driver is left as it is.
    """
    stripped = url.strip()
    for prefix in ("postgres://", "postgresql://"):
        if stripped.startswith(prefix):
            return "postgresql+asyncpg://" + stripped[len(prefix) :]
    return url


def apply(environ: MutableMapping[str, str] | None = None) -> None:
    """Set each Sane setting from Stax's where it is unset or empty.

    ``DATABASE_URL`` is the one setting changed in place: a URL with no driver
    gets asyncpg's (:func:`async_database_url`).
    """
    env = os.environ if environ is None else environ
    if env.get("DATABASE_URL"):
        env["DATABASE_URL"] = async_database_url(env["DATABASE_URL"])
    for key, value in sane_settings(env).items():
        if not env.get(key):
            env[key] = value
