# Stax backend

Python owns Stax's logic: the task list and its rules (urgency, the Eisenhower
and Triage matrices, recurrence, quick add, scoring), assignment to people and
teams, the job pool, chores and allowance, payments, comments and photos,
projects and work days, the roadmap, the assistant, notifications, invites and
who gets in (signing in is Sane's). The Next.js app in `../frontend/` only
renders screens and calls this API (it proxies `/api/*` here).

```
app/
  main.py      entrypoint (uvicorn app.main:create_app --factory)
  config.py    settings from the environment
  domain/      the app's own logic: no FastAPI, no SQL, no HTTP, no Sane imports
    rules.py   urgency, matrices, recurrence, quick add, scoring
    ports.py   what the domain needs from outside (Protocols)
  adapters/
    sql/         SQLAlchemy repositories, demo seed
    standalone/  Resend mail, web push, BlueBubbles, weather, Anthropic
  api/         FastAPI: /api/v1 routers, error envelope, dependencies
alembic/       Stax's migration track, in the stax schema (Sane's track runs first)
tests/         tests against a real migrated Postgres database
```

## Run

```bash
uv sync
uv run python -m app.cli db upgrade        # Sane's tables, then Stax's; needs DATABASE_URL
                                            # (../scripts/dev.sh does all of this)
uv run uvicorn app.main:create_app --factory --port 8000
```

API docs: http://localhost:8000/api/v1/docs

## Test

```bash
uv run ruff format --check . && uv run ruff check .
# The database tests need Postgres (Sane has no SQLite); without
# TEST_POSTGRES_URL they're skipped. TEST_DB_SUFFIX names the scratch databases
# apart when several runs share one server.
TEST_POSTGRES_URL=postgresql+asyncpg://postgres@localhost:5433/postgres uv run pytest -q
```

`../scripts/test.sh --postgres` starts a throwaway Postgres in Docker for you.
