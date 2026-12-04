#!/usr/bin/env bash
# Local dev in one command: Postgres in Docker, the API and the screens natively
# with reload. Open http://localhost:3000.
#
# With a .env (copied from .env.example), secrets come from wherever its
# SECRETS_PROVIDER switch points: the file itself, or 1Password. Without a .env,
# the app starts in demo mode: fictional data, demo logins, no secrets needed.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
db_port="${STAX_DEV_DB_PORT:-5432}"

docker compose -f "$root/deploy/compose.dev.yml" up -d --wait

export DATABASE_URL="postgresql://stax:stax@localhost:${db_port}/stax"
export API_INTERNAL_URL="http://localhost:8000"

run=()
if [ -f "$root/.env" ]; then
  run=("$root/scripts/with-secrets.sh")
else
  echo "dev.sh: no .env (copy .env.example), so starting in demo mode."
  export DEMO=1
  # sane-core's own keys: throwaway values, new each run (demo mode stores nothing
  # they'd need to read back).
  SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
  CONNECTIONS_MASTER_KEY="$(python3 -c 'import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())')"
  export SECRET_KEY CONNECTIONS_MASTER_KEY
fi

trap 'kill 0' EXIT

cd "$root/backend"
uv sync
"${run[@]}" uv run python -m sane_core.cli db upgrade   # Sane's tables, then Stax's
"${run[@]}" uv run uvicorn app.main:create_app --factory --reload --port 8000 &

cd "$root/frontend"
corepack enable >/dev/null 2>&1 || true
pnpm install
pnpm dev
