# CLAUDE.md — Stax

Orientation for a coding agent picking up this repo.

## What this is

**Stax**: a household work app. The admin keeps a private master list, assigns
jobs with a dollar value to family and hired crew, runs chores and allowance,
and tracks what each person has earned. See [`README.md`](./README.md).

## Stack

**Python owns the logic.** `backend/` is a FastAPI + SQLAlchemy 2 (async) +
Alembic service on Python 3.12 (uv). Its package is `backend/app/`: a pure
`domain/` (no web, SQL or Sane imports) behind ports, `adapters/sql` and
`adapters/standalone` implementing them, `api/` serving `/api/v1`, and `main.py`
as the entrypoint. The API is built by sane-core; Stax's tables live in the
`stax` Postgres schema with their own Alembic track (`python -m sane_core.cli
db upgrade` runs Sane's track, then Stax's), every household row points at the
household's Sane group, and reads go through one scoped function. Sign-in is
still Stax's own; see `docs/SANE.md`. The Next.js 15 app
(`frontend/`, pnpm) is screens only: server actions call the API through
`lib/api/server.ts`, and Next proxies `/api/*` to the backend. Don't add logic
or database access to the frontend.

## Where code lives

Sane App Dev Standard layout: one tree at the repo root, in the shape
`sane init` writes. `backend/`, `frontend/`, `deploy/` (compose files +
Dockerfiles), `scripts/` (`dev.sh`, `test.sh`, `with-secrets.sh`) and
`.env.example` (every key, no values; `.env` is git-ignored and its
`SECRETS_PROVIDER` switch picks the file or 1Password). There is no `code/`,
`proto/` or `prime/` folder: Stax is a prototype because of the adapters it
runs, and the move onto sane-core is one pull request (tag `proto-final` first).
The demo (`demo.stax.team`) is the same code with `DEMO=1` (see `docs/DEMO.md`).
Governance (`charter/`, `.specify/`, `specs/`, `docs/`, `_inbox/`) sits beside it.

## Run it

```bash
scripts/dev.sh     # Postgres in Docker, API :8000, screens :3000 (demo mode without .env)
scripts/test.sh    # ruff, pytest, alembic check, tsc, eslint, vitest, build
                   # --postgres runs the database tests (they need Postgres),
                   # --e2e the Playwright smoke tests
```

## Conventions

- Structured commits `YY.SS.VV type(scope): desc` (P68); docs `Title_Case_With_Underscores` (P69).
- Built through GitHub Spec Kit in-repo (`.specify/`, P95).
- Never commit secrets; CI's `.github/scripts/guard.py` fails on a committed `.env*` value.
- CI also runs Sane's shared gates (security, licences, tenant isolation, accessibility),
  and publishing waits for Sane's release gate (Trivy on both images). The gates are
  vendored as `.github/workflows/sane-*.yml`, copied while tortu-ai/sane was
  private; each header names the Sane tag it came from. Sane is public now, so
  each copy can become a one-line `uses:` call.

## Governance

Charter narrative in `charter/stax-constitution.md`; machine variables in
`charter/stax-definition.yaml`. Where they differ from the Sane App Dev Standard,
the standard wins (amendment drafted in `_inbox/`).
