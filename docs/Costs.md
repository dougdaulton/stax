# Costs

Stax's running costs are declared in
[`backend/pyproject.toml`](../backend/pyproject.toml), under
`[[tool.sane.costs.fixed]]`, and served by Sane's costs plugin
(`sane-plugin-costs`, pinned in `[tool.sane.plugins]`) at
`GET /api/v1/plugins/costs`. Sane watches no bills: the numbers are only what
that file says. Change a cost there; it is read once, at startup.

Reading them takes a Sane service key with `costs.read`, sent as
`Authorization: Bearer ...`. Each service that reads them (Helm, for one) gets
its own app-owned key, so each can be revoked on its own. Sane has no screen
for issuing keys yet; the plugin's README (tortu-community/sane, `plugins/costs`)
shows the short script.

## What is declared

Every amount below is an estimate from list prices (Dec 2026), not an
invoice. In the file, each estimate's note starts "Placeholder" and says what
it assumes.

| Service | What it's for | Declared | Kind |
|---|---|---|---|
| Hosting (DigitalOcean) | stax.team and demo.stax.team | $3.00/month | Estimate: a $24/month droplet shared evenly by 8 apps, no backups |
| Database (Postgres) | Stax's data | $0 | Included in hosting: a container on the same droplet |
| Domain stax.team | The site's address | $51.48/year ($4.29/month) | Estimate: Namecheap's .team renewal price; registrar not recorded |
| Email (Resend) | Sign-in links, invites, notification emails; optional | $0 | Estimate: the free plan (3,000 a month, 100 a day) |
| Assistant (Anthropic API) | The assistant; optional | $0 | Metered, see below |
| Push notifications (Web Push) | Push delivery; optional | $0 | Free |
| Text messages (BlueBubbles) | iMessage/SMS from a Mac; optional | $0 | Free, self-hosted |
| Work-day weather (Open-Meteo) | The forecast on work days | $0 | Free for non-commercial use |
| Google sign-in (Google OAuth) | Sign-in; optional | $0 | Free |

Declared monthly total: **$7.29** (USD).

## Not in the declaration yet

- **Estimates, not invoices.** Hosting, the domain and Resend need their real
  figures. Hosting assumes Stax's even share of the shared droplet; the first
  year of stax.team may have cost less on a promotion, so the renewal price is
  used.
- **The Anthropic API is metered.** The assistant calls it with the
  household's own key (`ANTHROPIC_API_KEY`, or the key an admin saves in
  Settings), only when someone uses it; the public demo's scripted stand-in
  never calls it. The plugin takes fixed costs only, so the assistant is
  declared at $0 and the real spend is in the Anthropic console. A monthly
  estimate could replace the 0 once there's a few months of usage.
- **Not counted:** the Mac that runs BlueBubbles, and droplet backups.
- **Open-Meteo is free for non-commercial use only** (under 10,000 calls a
  day). If Stax ever charges or carries ads, it needs a paid Open-Meteo API
  plan. Its data is CC BY 4.0, so the screens credit it, linked, beside every
  forecast ([`PRIOR_ART.md`](PRIOR_ART.md)).
- **Revenue:** none. Payments between household members (Venmo, cash, ...)
  happen outside the app; Stax only records them. The plugin has no place for
  revenue.
