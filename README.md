<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg">
  <img src="docs/images/logo-light.svg" alt="Stax" width="258">
</picture>

**Household work, assigned, tracked, and paid.**<br>
A private master list for whoever runs the house, and a phone app for the
family, kids and hired help who do the jobs.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![CI](https://github.com/dougdaulton/stax/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/dougdaulton/stax/actions/workflows/ci.yml)

[Live demo](https://demo.stax.team) · [Docs](docs/) · [Features](docs/FEATURES.md) · [Screenshots](docs/SCREENSHOTS.md) · [Changelog](CHANGELOG.md)

</div>

<!--
  SCREENSHOT PLACEHOLDER (hero). Capture from the demo (fictional data only),
  save as docs/images/hero-light.png and docs/images/hero-dark.png, then
  replace this comment with:

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/hero-dark.png">
    <img src="docs/images/hero-light.png" alt="The admin's master list in Stax" width="900">
  </picture>
</p>
-->

## What it does

- **A private master list.** Everything the house and property need, with
  priority, due date, repeat rule, tags and a dollar value. Quick add reads
  `Mow lawn @yard !p1 $20 #weekend due:sat every:week`.
- **Jobs for the crew.** Assign a task and a copy lands on that person's or
  team's phone, with its value. Nobody else sees the master list.
- **Chores, allowance and earnings.** Family chores sit apart from paid jobs;
  everyone sees what they've earned, and the admin verifies and marks it paid.
- **Projects and work days.** Tasks with dependencies, and work days that
  invite the crew, check the forecast and run a shared checklist.
- **An optional assistant** that turns a pasted list into draft tasks for the
  admin to review.

[See all features →](docs/FEATURES.md)

## Quickstart

Try the demo on your machine (Docker; no accounts or keys). It's seeded with a
fictional household, so nothing in it is real:

```bash
docker compose -f deploy/compose.yml -f deploy/compose.demo.yml up --build
```

Then open <http://localhost:3000> and press **Enter as admin**.

To work on it you need Python 3.12 with [uv](https://docs.astral.sh/uv/),
Node 24 with pnpm, and Docker:

```bash
scripts/dev.sh
```

```bash
scripts/test.sh
```

<details>
<summary>Real secrets, 1Password and deploying</summary>

Copy `.env.example` to `.env` (git-ignored) and set `SECRETS_PROVIDER` to `env`
or `1password`. Every setting, the 1Password layout and the deploy steps are in
[`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) and
[`deploy/README.md`](deploy/README.md). The public demo's runbook is
[`docs/DEMO.md`](docs/DEMO.md).

</details>

## How it's built

Python owns the logic (FastAPI, SQLAlchemy 2, Alembic); Next.js 15 renders the
screens. Stax runs on [Sane](https://github.com/tortu-ai/sane): sane-core builds
the API and handles sign-in, and Stax's tables live in their own `stax`
Postgres schema beside Sane's ([how it maps](docs/SANE.md)).

```
backend/                    Python API: all the logic
  app/domain/               the app's own rules + ports (no web or SQL)
  app/adapters/             SQL on Sane's conventions, mail, push, weather, Anthropic
  app/api/                  FastAPI /api/v1
  alembic/  tests/          migrations; tests against a real Postgres
frontend/                   Next.js screens; unit and browser tests
deploy/                     compose files and Dockerfiles
scripts/                    dev.sh, test.sh, with-secrets.sh
docs/                       features, screenshots, development, Sane, demo
charter/  .specify/  specs/ governance and Spec Kit features
```

## Status

**Alpha.** Stax is in daily use at [stax.team](https://stax.team) on Sane, and
every feature in the list works today. Next: mail, push and weather move onto
Sane Connections, as the Anthropic key already has (see
[where Stax differs from Sane today](docs/SANE.md#where-this-differs-from-sane-today)).

## Credits

Stax builds on open-source work credited in [`docs/PRIOR_ART.md`](docs/PRIOR_ART.md),
along with what is new here. It is co-coded with AI agents
([how](docs/Built_With_AI.md)).

---

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Apache-2.0](LICENSE)

Built by [Doug Daulton](https://github.com/dougdaulton) / [Tortu](https://tortu.ai)
