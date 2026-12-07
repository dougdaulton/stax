# Developing Stax

How to run Stax, what its secrets are, how every change is checked and how it
ships. The [README](../README.md) has the short version.

## Run it

Needs Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 24 with corepack
(pnpm), and Docker for the dev database.

```bash
scripts/dev.sh     # Postgres in Docker, API on :8000, screens on :3000
scripts/test.sh    # what CI runs; add --postgres and --e2e for more
```

Without a `.env`, `dev.sh` starts in demo mode. Copy `.env.example`
to `.env` to use real secrets (next section).

## Secrets

[`.env.example`](../.env.example) lists every key, empty. Copy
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

## Deploy

Merging to `main` builds both images and pushes them to GHCR, tagged with the
commit SHA, once Sane's release gate passes ([`publish.yml`](../.github/workflows/publish.yml)):
gitleaks, Semgrep, `pip-audit` and `pnpm audit`, plus a Trivy scan of both
images that fails on HIGH or CRITICAL vulnerabilities with a fix. A pull
request that changes what goes into the images runs the gate without
publishing. Deploying is manual for now; the steps, including the one-time
cutover from the old Next.js-only stack, are in
[`deploy/README.md`](../deploy/README.md). The demo's steps are
in [`DEMO.md`](DEMO.md).

## How it's checked

Every pull request runs [CI](../.github/workflows/ci.yml):

- **Backend:** ruff (lint and format), pytest on Postgres against a real
  migrated database, and the deploy step (`python -m sane_core.cli db upgrade`)
  + `alembic check` on an empty Postgres, so a model change without a migration
  fails.
- **Screens:** type-check, ESLint, unit tests (Vitest), a production build, and
  browser smoke tests (Playwright) against demo mode.
- **Images:** both Docker images build.
- **Sane's shared gates** (copies of tortu-ai/sane's reusable workflows,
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

## The assistant, scored

[`Assistant_Eval.md`](Assistant_Eval.md) scores the assistant on 14
fixed cases (lists, plain sentences, dates, repeats, pay, captains, a message
with nothing to do), through the same prompt and clean-up the app uses:

| Model | Cases fully right | Checks right |
|---|---|---|
| Scripted demo stand-in | 5 of 14 | 50 of 71 (70%) |
| Claude (the app's default model) | not run yet | not run yet |

The scripted run is in the test suite. The Claude run needs a key and makes 14
paid API calls, so it's run by hand (`uv run python -m app.evals.assistant --model claude`).

## Costs

Stax declares its running costs in `backend/pyproject.toml` for Sane's costs
plugin; see [`Costs.md`](Costs.md).
