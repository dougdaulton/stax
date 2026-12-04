"""CI guard from the Sane App Dev Standard (section 7): nothing skips quietly.

Fails when:
- an app listed in APPS is missing its backend (pyproject.toml + tests/) or its
  frontend (package.json + tests in test/, tests/ or e2e/),
- an app has no secrets template (.env.example),
- a pyproject.toml or package.json sits anywhere but a listed app's backend/
  or frontend/, so CI wouldn't test it,
- the repo commits any .env* file but a template, or a template holds a value
  for anything but the secrets switch and its settings that aren't secret.

Whether pytest finds at least one test is checked by pytest itself: it fails
with "no tests ran".

Usage: python .github/scripts/guard.py .   (the app root; one tree per repo)
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHECKS = {
    "backend": ("pyproject.toml", ("tests",)),
    "frontend": ("package.json", ("test", "tests", "e2e")),
}
# Template keys allowed a value: the switch and its settings that aren't secret.
TEMPLATE_SETTINGS = {"SECRETS_PROVIDER", "SECRETS_APP", "APP_ENV"}


def main(apps: list[str]) -> int:
    errors: list[str] = []
    if not apps:
        errors.append("no apps listed")
    for app in apps:
        base = ROOT / app
        if not base.is_dir():
            errors.append(f"{app}: listed but missing")
            continue
        for part, (manifest, test_dirs) in CHECKS.items():
            if not (base / part / manifest).is_file():
                errors.append(f"{app}/{part}: no {manifest}")
            if not any(any((base / part / d).glob("*")) for d in test_dirs):
                where = ", ".join(f"{d}/" for d in test_dirs)
                errors.append(f"{app}/{part}: no tests in {where}")
        if not (base / ".env.example").is_file():
            errors.append(f"{app}: no .env.example secrets template")

    tracked = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.splitlines()

    expected = {
        Path(app, part, manifest)  # Path(".", "backend", ...) == Path("backend", ...)
        for app in apps
        for part, (manifest, _) in CHECKS.items()
    }
    for path in tracked:
        p = Path(path)
        if p.name in ("pyproject.toml", "package.json") and p not in expected:
            errors.append(f"{path}: not in a listed app's backend/ or frontend/, so CI skips it")
        if p.name.startswith(".env"):
            if p.name != ".env.example":
                errors.append(f"{path}: only the .env.example template may be committed")
                continue
            for n, line in enumerate((ROOT / p).read_text().splitlines(), 1):
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                value = value.split(" #", 1)[0].split("\t#", 1)[0].strip().strip("'\"")
                if value and key.strip() not in TEMPLATE_SETTINGS:
                    errors.append(f"{path}:{n}: {key.strip()} has a value; templates hold none")

    for e in errors:
        print(f"::error::{e}")
    print("guard: ok" if not errors else f"guard: {len(errors)} problem(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
