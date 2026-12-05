"""Stax's household roles as Sane membership roles.

A person's household role (``stax.users.role``: admin, captain, member) is
mirrored onto their Sane account's membership of Stax's group, so Sane's own
screens and checks see the same thing. Admin and member are Sane's own roles;
captain is Stax's, registered in Sane's access registry as ``stax.captain``
(an app's role keys start with its id). A captain sees what a member sees in
Sane; what a captain may do in Stax (the assistant, crew lists) is Stax's own
check, on the household role.
"""

from __future__ import annotations

from sane_core.access.registry import ADMIN_ROLE, SANE_ROLES, get_access_registry

from .sane_env import APP_ID

CAPTAIN_ROLE = f"{APP_ID}.captain"

# Household role -> Sane membership role.
MEMBERSHIP_ROLE = {"admin": ADMIN_ROLE, "captain": CAPTAIN_ROLE, "member": "member"}


def register_roles() -> None:
    """Add ``stax.captain`` to the install's registry (safe to call again)."""
    registry = get_access_registry()
    registry.add_role(
        CAPTAIN_ROLE,
        owner=APP_ID,
        permissions=SANE_ROLES["member"],
        label_key="stax.role.captain",
    )


def membership_role(household_role: str) -> str:
    return MEMBERSHIP_ROLE.get(household_role, "member")
