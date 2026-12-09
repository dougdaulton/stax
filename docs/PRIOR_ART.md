# Prior Art

Stax is built on other people's open-source work and a few outside services.
This page credits the projects it depends on, copies from, or borrows ideas
from, and says plainly which part, if any, is new.

Licences and full notice texts are in [`THIRD_PARTY_NOTICES`](../THIRD_PARTY_NOTICES)
(written by `python3 scripts/licenses.py notices`). This page is the readable
credit list, not the legal one.

Last reviewed: December 2026, at 26.00.051.

## Built on Sane

Stax runs on [Sane](https://github.com/tortu-community/sane) (Apache-2.0, same
owner). sane-core 1.1.0a3 builds Stax's API, runs sign-in (Google and emailed
links), and supplies the tenant scope, the error envelope, translations, the
encrypted Connection that holds the Anthropic key, and the migration runner.
Sane's costs plugin (`sane-plugin-costs` 0.1.0) serves Stax's declared running
costs ([`Costs.md`](Costs.md)). The repo layout is the one `sane init` writes,
and the CI gates in `.github/workflows/sane-*.yml` are copied from Sane at
`core/v1.1.0a3`. See [`SANE.md`](SANE.md).

Everything Sane itself builds on (FastAPI, SQLAlchemy, procrastinate on
psycopg, Pydantic AI, structlog and the rest) is credited on
[Sane's own Prior Art page](https://github.com/tortu-community/sane/blob/main/docs/PRIOR_ART.md)
and listed with its licence in Stax's `THIRD_PARTY_NOTICES`.

## Code copied in

| What | From | Licence | Where |
|---|---|---|---|
| Spec, plan and tasks templates, scripts and the agent-context extension | [GitHub Spec Kit](https://github.com/github/spec-kit) | MIT | `.specify/`, licence in `.specify/LICENSE.spec-kit` |
| The error-envelope and session conventions in `app/api/` and `app/adapters/sql/auth_store.py` | sane-core | Apache-2.0 | `backend/`, noted in `backend/NOTICE` |
| The CI gates (security, licences, tenant isolation, release) and Semgrep's XSS rules | Sane at `core/v1.1.0a3` | Apache-2.0 | `.github/workflows/sane-*.yml`, `.semgrep/` (each header says so) |
| The licence check and notices script | Sane's `scripts/licenses.py` | Apache-2.0 | `scripts/licenses.py` |

We found no other third-party application code copied or adapted into Stax.

## Libraries Stax runs on

### Backend (`backend/`)

| Project | Licence | What Stax uses it for |
|---|---|---|
| [FastAPI](https://fastapi.tiangolo.com) and Starlette | MIT, BSD-3-Clause | The `/api/v1` routes |
| [Uvicorn](https://www.uvicorn.org) | BSD-3-Clause | The server |
| [SQLAlchemy 2](https://www.sqlalchemy.org) (async) and [asyncpg](https://github.com/MagicStack/asyncpg) | MIT; Apache-2.0 | The SQL adapter and Postgres driver |
| [Alembic](https://alembic.sqlalchemy.org) | MIT | Stax's own migration track (the `stax` schema) |
| [pydantic-settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/) | MIT | Settings |
| [HTTPX](https://www.python-httpx.org) | BSD-3-Clause | Calls to Resend, BlueBubbles, Open-Meteo and push services |
| [Anthropic Python SDK](https://github.com/anthropics/anthropic-sdk-python) | MIT | The assistant |
| [cryptography](https://cryptography.io) | Apache-2.0 or BSD-3-Clause | Reading the key the old app saved, once |
| [Pillow](https://python-pillow.org) | MIT-CMU | Photos re-encoded with metadata stripped, and thumbnails |
| [pillow-heif](https://github.com/bigcat88/pillow_heif) on [libheif](https://github.com/strukturag/libheif) and [libde265](https://github.com/strukturag/libde265) | BSD-3-Clause; LGPL-3.0 | iPhone (HEIC) photos turned into JPEG; decode only (see "Licence notes") |
| [pywebpush](https://github.com/web-push-libs/pywebpush) with py-vapid and http-ece | MPL-2.0 (used unmodified) | Web Push notifications |
| [python-multipart](https://github.com/Kludex/python-multipart) | Apache-2.0 | Photo and video uploads |
| [Babel](https://babel.pocoo.org) | BSD-3-Clause | API messages from `.po` files |

`authlib` and `itsdangerous` are declared in `backend/pyproject.toml`, but
Stax's own code doesn't import them. Plus the libraries these pull in, about
100 Python packages in all, each listed with its licence in
`THIRD_PARTY_NOTICES`. Two are copyleft and used unmodified: psycopg
(LGPL-3.0, through sane-core) and certifi (MPL-2.0).

### Screens (`frontend/`)

| Project | Licence | What Stax uses it for |
|---|---|---|
| [Next.js](https://nextjs.org) and [React](https://react.dev) | MIT | The screens, server actions and the `/api/*` proxy |
| [next-intl](https://next-intl.dev) | MIT | Translations (`frontend/messages/`) |
| [Serwist](https://serwist.pages.dev) | MIT | The service worker: offline cache, push and the icon badge |
| [date-fns](https://date-fns.org) | MIT | Dates |
| [Tailwind CSS](https://tailwindcss.com) | MIT | Styling, compiled in |

Next.js installs [sharp](https://sharp.pixelplumbing.com) (Apache-2.0) for
image resizing, and Stax uses it to draw its icons. Its prebuilt binary carries
libvips (LGPL-3.0), used unmodified.

## Services

| Service | What Stax uses it for | Terms that matter |
|---|---|---|
| [Open-Meteo](https://open-meteo.com) | The forecast on work days | Data under [CC BY 4.0](https://open-meteo.com/en/licence): Stax shows "Weather data by Open-Meteo.com", linked, beside every forecast. The free API is for [non-commercial use](https://open-meteo.com/en/terms) only, under 10,000 calls a day; if Stax ever charges or carries ads, it needs a paid Open-Meteo plan. |
| [Anthropic API](https://www.anthropic.com) | The assistant, optional, on the household's own key | Metered per token; the public demo never calls it |
| [Resend](https://resend.com) | Sign-in links, invites and notification email, optional | Free plan: 3,000 emails a month, 100 a day |
| Web Push (the browsers' push services) | Notifications and badge counts, optional | Free; signed with Stax's VAPID keys |
| [BlueBubbles](https://bluebubbles.app) | Texts through iMessage from a self-hosted Mac, optional | Apache-2.0 software. BlueBubbles isn't affiliated with or endorsed by Apple, and neither is Stax; iMessage is Apple's trademark. |
| Google sign-in (OAuth, through Sane) | Sign-in, optional | Free |

What each costs is in [`Costs.md`](Costs.md).

## Standards and ideas borrowed

| Idea | From | In Stax |
|---|---|---|
| Repeating tasks: four presets (daily, weekly, every two weeks, monthly), each next date counted from the last due date, month ends clamped as date-fns `addMonths` does | Common to-do apps | `backend/app/domain/rules.py`. Not RFC 5545: no RRULE. |
| Quick add with shortcuts (`@category !p1 $20 #tag due:sat every:week`) | Todoist's quick add | `rules.py` |
| Urgent-and-important matrix | The Eisenhower Matrix | The Matrix view |
| Marking something urgent needs a written cost of delay | Don Reinertsen's Cost of Delay (also in SAFe's WSJF) | The Triage view (`rules.py::requires_delay_consequence`) |
| Late work without shame: no leaderboards, capped escalation | Self-Determination Theory | The Patterns screen, `rules.py::compute_urgency` |
| Web Push with VAPID | RFC 8030, RFC 8291, RFC 8292 | `adapters/standalone/push.py` |
| An icon badge for what's waiting | The W3C Badging API | `frontend/components/badge.tsx`, `frontend/app/sw.ts` |
| Installable phone app | Web App Manifest and service workers (PWA) | `frontend/public/`, `frontend/app/sw.ts` |
| A domain with no framework imports, behind ports | Alistair Cockburn's ports and adapters (hexagonal architecture) | `backend/app/domain/`, `backend/app/adapters/` |
| Spec, then plan, then tasks | [GitHub Spec Kit](https://github.com/github/spec-kit) | Every feature |
| Accessibility target | [WCAG 2.1 AA](https://www.w3.org/TR/WCAG21/) | axe checks in CI |

## Built and checked with

uv, hatchling, ruff, pytest, pip-audit, pip-licenses, pnpm, TypeScript,
ESLint, Vitest, Playwright with axe-core, Docker, gitleaks, Semgrep, Trivy and
GitHub Actions. Built with AI coding agents ([`Built_With_AI.md`](Built_With_AI.md)).

## Licence notes

- **pillow-heif.** Its source is BSD-3-Clause, but its PyPI wheels bundle the
  x265 encoder and so are GPL-2.0 as a whole, which can't ship with
  Apache-2.0 Stax. Stax only decodes HEIC, so the backend image builds
  pillow-heif from source against a libheif with every encoder off and
  libde265 (LGPL-3.0) as its only decoder, as Sane's own image does
  (`deploy/Dockerfile.backend`). The libraries' licence texts and exact
  versions ship in the image under `/opt/heif/share/doc`. Outside the image
  (local development and CI tests) `uv sync` still installs the wheel; that
  copy isn't distributed. `THIRD_PARTY_NOTICES` is generated from the lockfile,
  so its pillow-heif entry shows the wheel.
- **Copyleft dependencies, all used unmodified:** psycopg (LGPL-3.0), libheif
  and libde265 (LGPL-3.0), libvips in sharp's binary (LGPL-3.0), pywebpush,
  py-vapid and certifi (MPL-2.0). The CI licence gate allows LGPL and fails on
  GPL or AGPL.

## What's new here

We checked the parts of Stax that looked most like our own against what
already exists. One is a combination we didn't find elsewhere; the rest are
common.

| Feature | Closest prior art | Verdict |
|---|---|---|
| One admin runs both the family's chores and allowance and paid hired help, with everyone's earnings on one ledger | Allowance apps (Homey, Greenlight, S'moresUp) pay kids only; household-staff apps (Domo Household) pay staff but have no kids or chores; field-service tools (Jobber) are for businesses | Fresh combination |
| A job pool people claim from, held until the admin approves | Greenlight's "Up for grabs" chores; ChoreOps for Home Assistant | Already common |
| An assistant that turns a pasted list or a chat into draft tasks with assignees, values and due dates | Todoist Ramble; Donetick's plain-English dates; Skylight Sidekick; ChoreBot | Already common |
| Work days that show the forecast, with invites people can accept, decline or answer with another date | Outlook's weather bar; Google Calendar's "propose a new time"; rain reschedules in LawnPro and Aspire | Already common |
| Texts through iMessage via a self-hosted BlueBubbles server | The Home Assistant BlueBubbles integration; Hermes Agent | Already common |

The assistant has a published eval ([`Assistant_Eval.md`](Assistant_Eval.md)),
which is unusual for a household app, but only the demo's scripted stand-in has
been scored so far (5 of 14 cases fully right). The run against Claude, the
model the app actually uses, hasn't been done yet, so there is no measured
accuracy for the real assistant.

## Keeping this page current

When a pull request adds a dependency, copies code in, adds an outside service
or adds a feature we think is new, it updates this page in the same pull
request, and reruns `python3 scripts/licenses.py notices` so
`THIRD_PARTY_NOTICES` matches the lockfiles. Copied code also gets a licence
file and an entry in `BUNDLED_DATA` in `scripts/licenses.py`.
