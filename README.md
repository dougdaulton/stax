# Stax

A household work app. One person keeps the master list of everything the house
and property need and hands jobs to family, kids and hired help, with a dollar
value on each. Everyone else installs it on their
phone and sees only their own jobs.

[stax.team](https://stax.team) · [Demo](https://demo.stax.team) · Built on
[Sane](https://sane.build) ([repo](https://github.com/tortu-community/sane)) ·
[History](docs/HISTORY.md)

## See it running

**Live demo: <https://demo.stax.team>.** Press **Enter as admin** to be the
household's admin, or **Enter as** on any crew member to see their phone
view. It's seeded with a fictional household (the Riveras and their helpers),
about eight weeks of history, so nothing in it is real.

Or run the same demo yourself in one command (Docker, no accounts or keys):

```bash
docker compose -f deploy/compose.yml -f deploy/compose.demo.yml up --build
# open http://localhost:3000 and press Enter as admin
```

---

## What it does

- **A private master list.** Tasks with priority, due date, repeat rule, tags,
  colour and value. Quick add reads `Mow lawn @yard !p1 $20 #weekend due:sat
  every:week`. Sort by a score (priority, age, how close the due date is), or
  lay the list out on an Eisenhower or Triage matrix; under Triage, flagging
  something urgent needs a written cost of delay.
- **Jobs for the crew.** Assigning a task puts a copy on that person's or team's
  list with its value. Crew mark progress, add notes and photos, and see their
  own earnings. A job pool lets the first taker claim open work.
- **Chores and allowance** for the family, separate from paid jobs.
- **Earnings.** Each person sees what their finished jobs have earned; the admin
  verifies work and marks it paid. Stax keeps each person's preferred payment
  method and handle on file, never bank details.
- **Projects and work days.** Projects group tasks with dependencies; a work day
  invites crew, checks the forecast, and runs a shared checklist.
- **An assistant** (optional, with an Anthropic key) that turns a pasted list
  or a conversation into draft tasks, with assignees, for the admin or a
  captain to review and commit. The public demo uses a scripted stand-in
  instead, so it never needs a key or spends money, and it resets every night.
- **Phone-first PWA** with push notifications, plus a roadmap everyone can vote on.

Roles: **admin** (the owner: everything), **captain** (runs a team's jobs) and
**member**. Sign-in is invite-only, with Google or an emailed link.

---

## How it's built

All of the logic is Python. The screens are a thin Next.js app.

- **Backend** ([`backend/`](backend)): FastAPI, SQLAlchemy 2
  (async), Alembic, Python 3.12 with uv. A pure `domain/` (no web, SQL or HTTP
  imports) holds the rules: urgency, the matrices, recurrence, quick add,
  assignment and payment state, permissions. `adapters/` implement its ports;
  `api/` serves `/api/v1`.
- **Screens** ([`frontend/`](frontend)): Next.js 15, React 19,
  Tailwind 4, Serwist for the service worker. Server components and actions call
  the API with the visitor's session; Next proxies `/api/*` to it.
- **On sane-core.** The API is built by sane-core, and Stax's tables live in
  their own `stax` Postgres schema beside Sane's, scoped to the household's Sane
  group through one scoped read. Sign-in moves onto Sane's next. See
  [`docs/SANE.md`](docs/SANE.md).
- **Layout** follows the Sane App Dev Standard: one tree at the repo root, in
  the shape `sane init` writes (`backend/app/` with `domain/`, `adapters/` and
  `api/`, then `frontend/`, `deploy/`, `scripts/` and a committed secrets
  template, `.env.example`). sane-core installs from the public tortu-community/sane
  repository at its release tag.

---

## Is it right? How it's checked

Every pull request runs [CI](.github/workflows/ci.yml):

- **Backend:** ruff (lint and format), pytest on Postgres against a real
  migrated database, and the deploy step (`python -m sane_core.cli db upgrade`)
  + `alembic check` on an empty Postgres, so a model change without a migration
  fails.
- **Screens:** type-check, ESLint, unit tests (Vitest), a production build, and
  browser smoke tests (Playwright) against demo mode.
- **Images:** both Docker images build.
- **Sane's shared gates** (copies of tortu-community/sane's reusable workflows,
  `.github/workflows/sane-*.yml`):
  - **Security:** gitleaks over the pull request's commits (`.gitleaks.toml`),
    Semgrep with the community rules plus Sane's XSS rules (`.semgrep/`),
    `pip-audit` and `pnpm audit` (high or critical). Also weekly, when
    gitleaks scans the whole history.
  - **Licences:** no GPL or AGPL dependency, Python or Node.
  - **Tenant isolation:** the tests marked `isolation` (`pytest -m isolation`):
    one household's tasks, lists, tags and projects never reach another
    household, through the API or the SQL repository.
  - **Accessibility:** axe-core at WCAG 2.1 AA on the login, sign-in link,
    admin and crew screens, light and dark, in demo mode (`pnpm test:a11y`).

The tests cover the parts that are easy to get wrong in a money app: who can see
and change which jobs, the assignment and payment states, recurrence that
doesn't drift, and that one household never sees another's rows.

### The assistant, scored

[`docs/Assistant_Eval.md`](docs/Assistant_Eval.md) scores the assistant on 14
fixed cases (lists, plain sentences, dates, repeats, pay, captains, a message
with nothing to do), through the same prompt and clean-up the app uses:

| Model | Cases fully right | Checks right |
|---|---|---|
| Scripted demo stand-in | 5 of 14 | 50 of 71 (70%) |
| Claude (the app's default model) | not run yet | not run yet |

The scripted run is in the test suite. The Claude run needs a key and makes 14
paid API calls, so it's run by hand (`uv run python -m app.evals.assistant --model claude`).

---

## Develop

Needs Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 24 with corepack
(pnpm), and Docker for the dev database.

```bash
scripts/dev.sh     # Postgres in Docker, API on :8000, screens on :3000
scripts/test.sh    # what CI runs; add --postgres and --e2e for more
```

Without a `.env`, `dev.sh` starts in demo mode. Copy `.env.example`
to `.env` to use real secrets (next section).

### Secrets

[`.env.example`](.env.example) lists every key, empty. Copy
it to `.env` (git-ignored) and set its `SECRETS_PROVIDER` switch:

- `env`: write the values into `.env`.
- `1password`: leave them empty; each is fetched from 1Password when the app
  starts. One item per environment, `stax-<APP_ENV>` (`stax-prod`,
  `stax-demo`), holds every value as a field labelled with the setting's name,
  unless the template line names another label. Set `OP_VAULT` to the vault's
  ID. Stax's own deployments use this.

`scripts/with-secrets.sh <command>` runs any command that way; `dev.sh` and the
deploy steps use it. Providers live in `scripts/secrets/providers/`, one module
each, so another password manager is one more file. CI fails if the repo commits
any `.env*` file but the template, or if the template holds a value.

| Variable | What it's for |
|---|---|
| `OWNER_EMAIL` | The admin account: whoever signs in with it first becomes admin. |
| `POSTGRES_PASSWORD` | The production database password. |
| `AUTH_GOOGLE_ID` / `AUTH_GOOGLE_SECRET` | Google OAuth client. Redirect URI `https://<site>/api/auth/callback/google`. |
| `RESEND_API_KEY` | Emailed sign-in links, invites and notifications. |
| `SIGNUP` / `ALLOWED_EMAILS` | Optional: who may make an account. `open` (default) lets anyone with a proved email make one, but only the owner, the household and invited people get into Stax; `allowlist` limits accounts to `OWNER_EMAIL` and `ALLOWED_EMAILS`. |
| `VAPID_PUBLIC_KEY` / `VAPID_PRIVATE_KEY` | Web push to phones. |
| `ANTHROPIC_API_KEY` | Optional: the assistant. Fills the key on first start only; after that an admin changes it in Settings. |
| `AUTH_SECRET` / `ENCRYPTION_KEY` | Optional: the old app's, to read the Anthropic key it saved, once, and move it into its connection. Without them, save the key again on Settings. Sign-in is Sane's, on `SECRET_KEY`. |
| `CONNECTIONS_MASTER_KEY` | Encrypts the Anthropic key (a Sane Connection). Keep a copy: without it a saved key can't be read and must be saved again. |
| `BLUEBUBBLES_URL` / `_PASSWORD` / `_GROUP_GUID` | Optional: group iMessage notifications through a BlueBubbles server. |

### Deploy

Merging to `main` builds both images and pushes them to GHCR, tagged with the
commit SHA, once Sane's release gate passes ([`publish.yml`](.github/workflows/publish.yml)):
gitleaks, Semgrep, `pip-audit` and `pnpm audit`, plus a Trivy scan of both
images that fails on HIGH or CRITICAL vulnerabilities with a fix. A pull
request that changes what goes into the images runs the gate without
publishing. Deploying is manual for now; the steps, including the one-time
cutover from the old Next.js-only stack, are in
[`deploy/README.md`](deploy/README.md). The demo's steps are
in [`docs/DEMO.md`](docs/DEMO.md).

---

## Project map

```
backend/                    Python API: all the logic
  app/main.py               entrypoint
  app/domain/               the app's own rules + ports
  app/adapters/             SQL (Sane conventions), mail, push, weather, Anthropic
  app/api/                  FastAPI /api/v1 (health at /api/v1/health)
  alembic/                  migrations
  tests/                    tests against a real Postgres
frontend/                   Next.js screens; test/ unit tests, e2e/ browser tests
deploy/                     compose files (base, dev, demo, prod) and Dockerfiles
scripts/                    dev.sh, test.sh, with-secrets.sh (+ secrets/ providers)
.env.example                secrets template: every key, no values
docs/                       SANE.md (migration), DEMO.md (demo runbook), costs
charter/, .specify/, specs/ governance, applies to the whole repo
```

Credits: the open-source work and services Stax builds on are in [`docs/PRIOR_ART.md`](docs/PRIOR_ART.md).

Costs: declared in `backend/pyproject.toml` for Sane's costs plugin; see [`docs/Costs.md`](docs/Costs.md). Built with AI coding agents; see
[`docs/Built_With_AI.md`](docs/Built_With_AI.md). Licensed under
[Apache-2.0](LICENSE).
