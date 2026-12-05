# sane-core awareness

All of Stax's logic is in a Python backend (`backend/`) laid out the way `sane init`
lays out a Sane app, so moving onto sane-core means swapping adapters, not
rewriting logic or moving folders. The Next.js screens only call the API.

## Stax runs on sane-core

The API is built by `sane_core.main.create_sane_app` (`backend/app/api/app.py`),
pinned to sane-core 1.1.0a3 (`backend/pyproject.toml`: the dependency, the git
tag in `[tool.uv.sources]` and `[tool.sane].sane_core_version`; bump all three
together). Stax's own routers mount first through `extra_routers`, so its
`/api/v1/health` answers where Sane has the same path. Signing in is Sane's
(below); Stax decides who in the household a signed-in account is.
Sane runs only on Postgres, in dev, tests and the browser smoke tests too.

### Stax's tables and migrations

Sane's tables live in the `sane` Postgres schema and Stax's in the `stax`
schema, in one database (Sane's docs/DATA_MODEL.md). Each schema has its own
Alembic track: Sane's ships inside sane-core, Stax's is `backend/alembic/`
(its version table is `stax.alembic_version`). One command runs both, Sane's
first, from `backend/`:

```bash
uv run python -m app.cli db upgrade
```

`python -m app.cli` is Sane's CLI with Stax's additions: it takes the plain
`postgresql://` URL the compose files give, refuses a database from before Sane
with a pointer to the one-time import (`import-legacy`,
[`Import_Legacy.md`](Import_Legacy.md)), and otherwise runs Sane's commands. The
compose `migrate` service runs it; `scripts/dev.sh`, the browser smoke tests and
CI run `python -m sane_core.cli db upgrade`, the same upgrade. `uv run alembic ...` in `backend/` works on Stax's track alone
(`alembic check`, `alembic revision --autogenerate`).

- **Group link:** the household is one Sane group. Every household row's
  `tenant_id` is a real foreign key to `sane.tenants.id` (Sane's
  `TenantScopedMixin`). Standalone Stax is one group, slug `stax`
  (`STAX_GROUP`, display name `STAX_GROUP_NAME`), found or made on first use by
  `adapters/sql/groups.py::ensure_group` through `Container.group_id()`. It
  replaces the old `STAX_TENANT_ID` setting (`local`).
- **Ids** are UUIDv7 strings (`sane_core.database.new_uuid`, through Sane's
  `UUIDMixin`); `created_at`/`updated_at` pairs come from Sane's
  `TimestampMixin`.
- **Old databases:** migration 0001 is a fresh baseline in the `stax` schema;
  it replaces the old track's 0001 (which converted the Drizzle tables in
  place) and 0002 (which unlinked old recurrence spawns). It refuses to run on
  a database that still has the pre-Sane tables in `public`, so a redeploy
  can't come up empty beside them: their rows move across with the import
  script first (a later pull request). That import has to carry 0002's data
  fix too, and map the old `local` tenant onto the household's group.
  `backend/tests/fixtures/drizzle_*.sql` keep the old app's schema and sample
  data for its tests.

### Costs, through Sane's costs plugin

Stax declares its running costs in `backend/pyproject.toml`
(`[[tool.sane.costs.fixed]]`) for Sane's optional costs plugin,
`sane-plugin-costs` 0.1.0. It installs from the same Sane release tag as
sane-core (`[tool.uv.sources]`, subdirectory `plugins/costs`) and is pinned in
`[tool.sane.plugins]`, the only plugins the host loads; bump the dependency,
the tag and the pin together. The plugin serves the declaration at
`GET /api/v1/plugins/costs` to an app-owned service key with `costs.read`, one
key per reading service; the keys live in Sane's tables, which Stax's database
doesn't hold until its schema moves onto Sane. `SANE_PLUGINS_DISABLED=costs`
switches it off. A bad declaration fails the plugin at startup (the app still
boots), so `tests/test_costs.py` checks the real file. See
[`Costs.md`](Costs.md).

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
| SQL adapter | `adapters/sql/` | SQLAlchemy + sane-core | tables in the `stax` schema, on Sane's mixins |
| Outside services | `adapters/standalone/` | httpx, pywebpush, anthropic | Resend, push and weather become managed Connections (the Anthropic key already is one) |
| HTTP | `api/` | FastAPI | routers mount in the Sane app's `api/v1` |

## Sane conventions already in place

- **Tenancy:** every household table (tasks, lists, teams, projects, payments,
  work days, invites, comments, media, roadmap, assistant chats, the audit log)
  carries `tenant_id` (a foreign key to `sane.tenants`) + `persona_id`, with
  one composite index each, through Sane's `TenantScopedMixin`. Every read of
  those tables goes through one function, `adapters/sql/base.py::scoped()`,
  which is Sane's `scope_to_tenant` with `include_deleted=True`: the queries on
  tasks and payments already leave soft-deleted rows out where they should
  (`deleted_at IS NULL`), so Sane's soft-delete filter isn't added on top and
  no read changes. Rows outside the scope are
  absent (404), never 403. Standalone runs use the household's one group and
  the `default` persona; `api/deps.py::tenant_scope` is the only place that
  decides, and it becomes `get_tenant_scope` once people are Sane users with
  memberships. `backend/tests/test_isolation.py` (the "Tenant isolation" CI
  gate) checks that every table is scoped or named as reached only through a
  scoped parent, and that another group's or persona's rows stay absent
  through the API and the SQL repository.
- **Join tables and users are not tenant-scoped**, as Sane's `users` isn't:
  they're only reached through a scoped parent. Stax's own rules (the admin's
  list is private, crew see their own jobs and their team's) sit on top of the
  tenant scope, in `domain/`.
- **Tables:** `String(36)` UUIDv7 ids, timezone-aware timestamps (Sane's
  mixins), Sane's constraint naming convention (`schema_metadata("stax")`),
  plain-text enums with CHECK constraints, jsonb documents.
- **Errors:** `{error, message, hint?, trace_id}` with Sane's slugs
  (`not_authenticated` 401, `not_allowed` 403, `not_found` 404,
  `validation_error` 422, `upstream_error` 502), built by sane-core's
  `error_response`. Each error names its string (`stax.error.*`) in
  `backend/app/locales`, Stax's catalog on `sane_core.i18n`, so `message` comes
  in the request's language; see `docs/TRANSLATIONS.md`.
- **Sign-in:** Sane's. Google and Sane's emailed link (no passwords), Sane's
  session in its httpOnly `sane_session` cookie, `/api/v1/auth/*` for
  providers, the link, Google and sign-out. `backend/app/sane_env.py` fills
  Sane's settings from Stax's names (`AUTH_GOOGLE_ID`, `AUTH_URL`, ...) and
  picks who may make an account (`SIGNUP`: open by default, or allowlist).
  Google's redirect URI is unchanged (`/api/auth/callback/google`).
- **Who gets in:** an account isn't a place in the household. The household's
  people stay `stax.users` (some never sign in: crew added by name), each
  linked to a Sane account (`account_id`) the first time they sign in. Stax
  lets in the owner (`OWNER_EMAIL`, made admin), people already in the
  household (matched by email), and people with an invite (by address, or the
  invite link's token, held in a `stax_invite` cookie for an hour while they
  sign in). Anyone else signed in gets `not_a_member` (403) and the login page
  says they need an invite (`backend/app/domain/access.py`).
- **Roles:** the household role (admin, captain, member) is mirrored onto the
  account's membership of Stax's group on every visit: admin and member are
  Sane's own roles, captain is Stax's `stax.captain`, registered in Sane's
  access registry (`backend/app/roles.py`).
- **Time:** the domain never reads the clock; a `Clock` port decides "now" and
  the household's "today" (`STAX_TIMEZONE`).
- **Audit:** state changes write `audit_log` rows through the `AuditLog` port.
- **API:** everything under `/api/v1`, health at `/api/v1/health`.

The table conventions and sign-in now come from sane-core itself. The error
envelope was copied before sane-core was a dependency (see `backend/NOTICE`).

## Where this differs from Sane today

- **Settings names** are unprefixed (`DATABASE_URL`, `AUTH_GOOGLE_ID`, …) so the
  existing `.env` keeps working. Sane would prefix app settings.
- **The household's people** stay Stax's own (`stax.users`), linked to Sane
  accounts, because some never sign in. Their role lives on `stax.users.role`
  and is copied to the Sane membership, not read from it.
- **Stax is invite-only** whatever Sane's sign-up gate lets in, so a stranger
  can hold a Sane account with no place in Stax.
- **The Anthropic key** is a Sane Connection owned by the app (`app:stax`,
  type `llm-anthropic`), encrypted with `CONNECTIONS_MASTER_KEY`. It is the
  household's key, so admins manage it on Stax's Settings page, not on Sane's
  per-user connections routes. On startup `ANTHROPIC_API_KEY` fills it when
  there is none yet, or else the key the old app saved in `settings` (AES-GCM
  under `ENCRYPTION_KEY` or `AUTH_SECRET`) is moved in and removed. After that
  the connection is the key: a restart never overwrites one saved on Settings,
  and a different `ANTHROPIC_API_KEY` only logs a warning.

## What a migration looks like

It is one short-lived pull request, in this repo:

1. Tag the last prototype commit `proto-final`, so the standalone build stays
   one checkout away.
2. Scaffold a fresh app with `sane init` in a scratch folder (it never writes
   into a non-empty one) and copy in what Stax lacks: the sane-core pin,
   `create_sane_app()` in `backend/app/main.py`, and its config and deploy
   files. `backend/app/domain/` stays as it is.
3. Write Sane adapters for the ports beside the old ones: repositories on Sane's
   session and `TenantScopedMixin`, mail and push from
   Connections. Then drop the `adapters/standalone/` pieces that Sane replaces.
4. Mount the routers from `api/v1/` in the Sane app, taking the scope from
   `get_tenant_scope` and the user from Sane's `CurrentUser`.
5. Keep the React screens, or turn the task view into page-view blocks.
