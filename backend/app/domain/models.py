"""Records shared by every domain. Plain dataclasses: no ORM, no pydantic, no web types.

Each domain module (tasks, people, ...) keeps its own records next to its service.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Role = Literal["admin", "captain", "member"]
ROLES: tuple[Role, ...] = ("admin", "captain", "member")

PaymentMethod = Literal["venmo", "paypal", "cashapp", "zelle", "cash"]
PAYMENT_METHODS: tuple[PaymentMethod, ...] = ("venmo", "paypal", "cashapp", "zelle", "cash")

NotifyPref = Literal["sms", "email", "both"]
NOTIFY_PREFS: tuple[NotifyPref, ...] = ("sms", "email", "both")


@dataclass(frozen=True)
class Scope:
    """Who is asking, and inside which tenant/persona.

    Mirrors Sane's ``TenantScope``. ``tenant_id`` and ``persona_id`` are text
    slugs (Sane uses ``String(100)``); standalone runs fill ``local`` and
    ``default``. Services take the scope as an argument and never read it from
    a global, so the Sane adapter only changes where it comes from.
    """

    user_id: str
    tenant_id: str
    persona_id: str


@dataclass(frozen=True)
class Principal:
    """The signed-in person: Sane's ``UserPublic`` plus Stax's household fields."""

    id: str
    email: str | None
    name: str | None
    image: str | None
    role: Role = "member"
    phone: str | None = None
    payment_method: PaymentMethod | None = None
    payment_handle: str | None = None
    notify_pref: NotifyPref = "email"

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def can_use_assistant(self) -> bool:
        return self.role in ("admin", "captain")
