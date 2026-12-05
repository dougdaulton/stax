"""Provider `1password`: each key comes from 1Password through the op CLI.

Every key becomes a secret reference in the environment, and the command runs
under `op run`, which swaps each reference for its value in memory. No value is
written to disk.

One item per app and environment, <app>-<env> (stax-prod, stax-demo), holds
every value as a field whose label is the setting's name. Sections only group
fields for people; a reference names the field by its label, so AUTH_SECRET for
stax in prod is op://<vault-id>/stax-prod/AUTH_SECRET. A template hint
`# op: OTHER_LABEL` reads a field with another label.

A key with no field in the item (or an empty one) is skipped when it is marked
`# optional`; a required one stops the command, naming the missing labels.

Needs: the op CLI signed in (laptop) or OP_SERVICE_ACCOUNT_TOKEN set (droplet),
and OP_VAULT set to the vault's ID (a reference can't hold the colon in the
vault's name, "Agent: Blackbird").
"""

from __future__ import annotations

import json
import shutil
import subprocess


def item_name(settings) -> str:
    return f"{settings['SECRETS_APP']}-{settings['APP_ENV']}"


def label(entry) -> str:
    """The field label a template entry reads: the key's name, or its hint."""
    return entry.op_hint or entry.key


def reference(entry, settings) -> str:
    return f"op://{settings['OP_VAULT']}/{item_name(settings)}/{label(entry)}"


def filled_labels(vault: str, item: str) -> set[str]:
    """Labels of the item's fields that hold a value. Values are dropped here."""
    proc = subprocess.run(
        ["op", "item", "get", item, "--vault", vault, "--format", "json"],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise SystemExit(f"secrets: can't read 1Password item {item!r} in vault {vault!r}")
    fields = json.loads(proc.stdout or "{}").get("fields", [])
    return {f.get("label", "") for f in fields if f.get("value")}


def prepare(keys, settings, command, *, labels=filled_labels, which=shutil.which):
    for need in ("SECRETS_APP", "APP_ENV", "OP_VAULT"):
        if not settings.get(need):
            raise SystemExit(f"secrets: SECRETS_PROVIDER=1password needs {need} in .env")
    if not which("op"):
        raise SystemExit("secrets: SECRETS_PROVIDER=1password needs the op CLI on PATH")

    item = item_name(settings)
    have = labels(settings["OP_VAULT"], item) if keys else set()
    missing = [label(e) for e in keys if not e.optional and label(e) not in have]
    if missing:
        raise SystemExit(f"secrets: 1Password item {item!r} has no value for: {', '.join(missing)}")
    env = {e.key: reference(e, settings) for e in keys if label(e) in have}
    return env, ["op", "run", "--", *command]
