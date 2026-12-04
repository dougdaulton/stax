#!/usr/bin/env bash
# Runs what CI runs, locally. Backend: ruff, pytest (the database tests need
# Postgres: set TEST_POSTGRES_URL, or --postgres starts the dev database; without
# it they're skipped), which includes the migration + alembic check tests.
# Screens: build, types, lint, unit tests. Plus the secrets switch's own tests.
# Add --e2e to run the browser smoke tests and the accessibility gate against demo mode.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
e2e=0
for arg in "$@"; do
  case "$arg" in
    --postgres)
      docker compose -f "$root/deploy/compose.dev.yml" up -d --wait
      export TEST_POSTGRES_URL="postgresql+asyncpg://stax:stax@localhost:${STAX_DEV_DB_PORT:-5432}/stax"
      ;;
    --e2e) e2e=1 ;;
    *) echo "usage: $0 [--postgres] [--e2e]" >&2; exit 2 ;;
  esac
done

echo "== secrets switch"
python3 -m unittest discover -s "$root/scripts/secrets"

echo "== backend"
cd "$root/backend"
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run pytest

echo "== frontend"
cd "$root/frontend"
corepack enable >/dev/null 2>&1 || true
pnpm install --frozen-lockfile
pnpm build
pnpm typecheck
pnpm lint
pnpm test

if [ "$e2e" = 1 ]; then
  echo "== browser smoke tests"
  pnpm test:e2e
  echo "== accessibility (axe, WCAG 2.1 AA)"
  pnpm test:a11y
fi
