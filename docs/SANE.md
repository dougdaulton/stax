# sane-core awareness

All of Stax's logic is in a Python backend (`backend/`) laid out the way `sane init`
lays out a Sane app, so moving onto sane-core means swapping adapters, not
rewriting logic or moving folders. The Next.js screens only call the API.

## Stax runs on sane-core

The API is built by `sane_core.main.create_sane_app` (`backend/app/api/app.py`),
pinned to sane-core 1.1.0a3 (`backend/pyproject.toml`: the dependency, the git
tag in `[tool.uv.sources]` and `[tool.sane].sane_core_version`; bump all three
together). Stax's own routers mount first through `extra_routers`, so its
`/api/v1/health` and sign-in routes answer where Sane has the same path. Its
own database adapter, users and sign-in stay until the next steps move them
onto Sane's (schema, then sign-in). Sane runs only on Postgres, in dev and the
browser smoke tests too; the backend tests still run on SQLite as well until
the tables move into the `stax` schema.

### Installing sane-core while tortu-ai/sane is private

uv installs sane-core from the Sane repo at its release tag. The repo is
private, so:

- **CI** uses a read-only deploy key on tortu-ai/sane ("stax CI
  (read-only)"), stored here as the Actions secret `SANE_DEPLOY_KEY`, through
  `.github/actions/sane-access`. Pull requests without repo secrets (forks,
  Dependabot) can't install it.
- **Image builds** fetch it over SSH: `docker build --ssh default` (compose
  passes your ssh-agent), with a key that can read tortu-ai/sane. CI's image
  builds (`ci.yml`, the release gate and `publish.yml`) pass the deploy key.
- **Local dev** needs git access to tortu-ai/sane, as for any private repo.

When tortu-ai/sane goes public, delete the deploy key on sane, the
`SANE_DEPLOY_KEY` secret on stax, the sane-access step (that folder and every
`uses: ./.github/actions/sane-access` line, in `ci.yml`, `publish.yml` and the
`sane-*.yml` workflows) and the ssh mount in `deploy/Dockerfile.backend`. The
`[tool.uv.sources]` line keeps working as is.

### Sane's release gate

`publish.yml` pushes images only after Sane's release gate passes, and every
pull request runs Sane's shared CI gates (`ci.yml`: Security, Licences,
Tenant isolation, Accessibility). The workflows are copies (`.github/workflows/sane-sec-release.yml`, `sane-sec-continuous.yml`,
`sane-ci-licenses.yml` and `sane-tenant-isolation.yml`), because GitHub lets a repo call a
reusable workflow in a private repo only when both have the same owner. Each
copy's header names the Sane tag it came from (`core/v1.1.0a3`) and marks
every change with "Stax:"; once tortu-ai/sane is public, each becomes a
one-line `uses: tortu-ai/sane/.github/workflows/...@<tag>` call. The gate's
own config sits at the repo root: `.gitleaks.toml` (the tests' made-up keys),
`.semgrep/xss.yml` (Sane's XSS rules, unchanged) and `trivy-secret.yaml` (the
anthropic SDK's docstrings, which Trivy's secret scan misreads as a Google
key). Both runtime images take their distro's security fixes at build time
and drop the package managers they never run (pip, setuptools and wheel in
the API image; npm in the screens image), as Sane's own images do.

## Layout (the one tree `sane init` writes)

| Layer | Path | Imports | At migration |
|---|---|---|---|
| Domain rules | `backend/app/domain/` | stdlib only | stays where it is, unchanged |
| Ports | `domain/ports.py` and each domain's repository `Protocol` | domain | unchanged; Sane adapters implement them |
| Task view | `domain/task_view.py` | domain | feeds Sane page blocks instead of React props |
| SQL adapter | `adapters/sql/` | SQLAlchemy | tables move onto `sane_core.database.Base` |
| Outside services | `adapters/standalone/` | httpx, pywebpush, anthropic | Resend, push, weather and the Anthropic key become managed Connections |
| HTTP | `api/` | FastAPI | routers mount in the Sane app's `api/v1` |

## Sane conventions already in place

- **Tenancy:** every household table (tasks, lists, teams, projects, payments,
  work days, invites, comments, media, roadmap, assistant chats, the audit log)
  carries `tenant_id` + `persona_id` (`String(100)`, one composite index each)
  through `TenantScopedMixin`. Every read of those tables goes through one
  function, `adapters/sql/base.py::scoped()` (Sane's `scope_to_tenant`). Rows
  outside the scope are absent (404), never 403. Standalone runs use `local` /
  `default`; `api/deps.py::tenant_scope` is the only place that decides, and
  under Sane it becomes `get_tenant_scope`. `backend/tests/test_isolation.py`
  (the "Tenant isolation" CI gate) checks that every table is scoped or named
  as reached only through a scoped parent, and that another tenant's or
  persona's rows stay absent through the API and the SQL repository.
- **Join tables and users are not tenant-scoped**, as Sane's `users` isn't:
  they're only reached through a scoped parent. Stax's own rules (the admin's
  list is private, crew see their own jobs and their team's) sit on top of the
  tenant scope, in `domain/`.
- **Tables:** `String(36)` UUID ids, timezone-aware timestamps, Sane's
  constraint naming convention, plain-text enums with CHECK constraints.
- **Errors:** `{error, message, hint?, trace_id}` with Sane's slugs
  (`not_authenticated` 401, `not_allowed` 403, `not_found` 404,
  `validation_error` 422, `upstream_error` 502).
- **Auth:** opaque `secrets.token_hex(32)` session token in an httpOnly
  `sane_session` cookie, only its SHA-256 stored (`auth_sessions`); single-use
  hashed magic-link tokens (`magic_link_tokens`). Google OAuth via Authlib.
- **Time:** the domain never reads the clock; a `Clock` port decides "now" and
  the household's "today" (`STAX_TIMEZONE`).
- **Audit:** state changes write `audit_log` rows through the `AuditLog` port.
- **API:** everything under `/api/v1`, health at `/api/v1/health`.

The conventions are copied, not imported, because Sane is private; see
`backend/NOTICE`.

## Where this differs from Sane today

- **Settings names** are unprefixed (`DATABASE_URL`, `AUTH_GOOGLE_ID`, …) so the
  existing `.env` keeps working. Sane would prefix app settings.
- **One migration** (`0001_stax_schema`) adopts the old Drizzle tables in place:
  Postgres enums become text with CHECKs, timestamps become UTC-aware, household
  rows get the tenant columns. The old Auth.js tables (`accounts`, `sessions`,
  `verification_tokens`) stay, unused, and are excluded from `alembic check`.
- **The Anthropic key** an admin saves in Settings is stored encrypted in
  `settings` (AES-GCM, same format the old app wrote). Under Sane it becomes a
  Connection.

## What a migration looks like

It is one short-lived pull request, in this repo:

1. Tag the last prototype commit `proto-final`, so the standalone build stays
   one checkout away.
2. Scaffold a fresh app with `sane init` in a scratch folder (it never writes
   into a non-empty one) and copy in what Stax lacks: the sane-core pin,
   `create_sane_app()` in `backend/app/main.py`, and its config and deploy
   files. `backend/app/domain/` stays as it is.
3. Write Sane adapters for the ports beside the old ones: repositories on Sane's
   session and `TenantScopedMixin`, mail, push and the Anthropic key from
   Connections. Then drop the `adapters/standalone/` pieces that Sane replaces.
4. Mount the routers from `api/v1/` in the Sane app, taking the scope from
   `get_tenant_scope` and the user from Sane's `CurrentUser`.
5. Keep the React screens, or turn the task view into page-view blocks.
