# Stax demo mode

A fully isolated copy of Stax seeded with a **fictional** household (the Riveras
and their hired helpers), so anyone can tour the whole app without touching
production or any real data. It's the same code as production, run with `DEMO=1`.

## Run it on your machine

From `deploy/`:

```bash
docker compose -f compose.yml -f compose.demo.yml up --build
```

Open http://localhost:3000. No accounts, keys or 1Password needed.
`DEMO_PORT=8080` serves it on another port. Or, without Docker:
`scripts/dev.sh` with no `.env` starts in demo mode too.

## What demo mode changes

- **Sign-in:** Google and email sign-in are off, and one tap enters as the
  household's admin or any seeded crew member (captains, the kids, hired
  helpers). That only exists when `DEMO=1` (`POST /api/v1/demo/enter`): each
  seeded person gets a Sane account the first time and a Sane session, with no
  two-step sign-in.
- **Data:** on start the API runs `seed_demo()` once (a `demo_seeded` marker in
  `settings` makes it idempotent): about eight weeks of history across tasks,
  assignments, earnings, chores and allowance, the job pool, projects and
  dependencies, work days with crew invites, roadmap votes and assistant chats.
  Everyone is fictional, at `@example.com`.
- **Nightly reset:** anyone can sign in as the admin, so every night at
  `DEMO_RESET_AT` (default `04:00`, household time from `STAX_TIMEZONE`) the API
  empties the demo database, seeds the household again with dates relative to
  that day, and clears uploaded photos. `DEMO_RESET_AT=` (empty) turns it off.
  It refuses any database without the `demo_seeded` marker, so pointed at a
  real household by mistake it does nothing. To reset by hand now:
  `docker compose -f compose.yml -f compose.demo.yml exec backend python -m app.demo reset`.
- **Assistant:** the demo never calls Claude, even if `ANTHROPIC_API_KEY` is
  set, and Settings refuses to save a key. A scripted stand-in answers instead:
  one task per line, the quick-add shortcuts (`$20`, `!p1`, `#tag`, `due:sat`,
  `every:week`) and "to Rosa" / "for the Yard Crew" to place it. Its reply says
  it's a script, and its drafts commit like real ones. A public page anyone can
  type into never spends money this way.

## demo.stax.team

The hosted demo runs on the server from the same GHCR images as production, with
its own Sane keys (`SECRET_KEY` and `CONNECTIONS_MASTER_KEY`, never production's). The exact steps are
in [`deploy/README.md`](deploy/README.md), step 8. While the server runs Traefik
the demo uses `compose.demo-traefik.yml`; once it moves to the shared Caddy,
`compose.demo-edge.yml` takes its place.

## Isolation

- Its own compose project (`stax-demo`), so its own containers, network,
  database volume and uploads volume. It never points at production's database.
- The demo login and seeder only run with `DEMO=1`; production never sets it.

To start over completely (database and uploads volumes too):
`docker compose -f compose.yml -f compose.demo.yml down -v`, then up again. The
next start re-seeds.
