"""Domain errors.

Shaped like Sane's ``SaneError`` hierarchy (slug + HTTP status, message is
``str(exc)``, optional hint, and string keys with ``params``) so a Sane adapter
can subclass or map them 1:1. The core never imports FastAPI or Sane; the API
layer turns these into the ``{error, message, hint?, trace_id}`` envelope, with
``message`` (and ``hint``) in the request's language from the ``key``'s (and
``hint_key``'s) text in ``app/locales`` (see docs/TRANSLATIONS.md). ``message``
stays the English text, for logs and tests.
"""

from __future__ import annotations

from collections.abc import Mapping


class StaxError(Exception):
    slug: str = "internal_error"
    status: int = 500

    def __init__(
        self,
        message: str = "",
        *,
        hint: str | None = None,
        key: str | None = None,
        params: Mapping[str, object] | None = None,
        hint_key: str | None = None,
    ) -> None:
        super().__init__(message)
        self.hint = hint
        self.key = key
        self.params = dict(params or {})
        self.hint_key = hint_key


class NotAuthenticated(StaxError):
    slug = "not_authenticated"
    status = 401


class NotFound(StaxError):
    """Missing, or outside the caller's scope (absent, not 403)."""

    slug = "not_found"
    status = 404


class Forbidden(StaxError):
    """The caller can see the resource but may not perform this action."""

    slug = "not_allowed"
    status = 403


class AdminRequired(StaxError):
    slug = "admin_required"
    status = 403


class ValidationFailed(StaxError):
    slug = "validation_error"
    status = 422


class UpstreamError(StaxError):
    """A third-party service (mail, Anthropic, weather) failed."""

    slug = "upstream_error"
    status = 502


class Conflict(StaxError):
    """The request clashes with the current state (a duplicate, a cycle, a stale claim)."""

    slug = "conflict"
    status = 409


class TooLarge(StaxError):
    slug = "too_large"
    status = 413


class UnsupportedMedia(StaxError):
    slug = "unsupported_media_type"
    status = 415
