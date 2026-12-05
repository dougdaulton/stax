# Importing a Stax database from before Sane

Stax before Sane kept its tables in Postgres's `public` schema. Stax on Sane
keeps the same tables in the `stax` schema, every household row in one Sane
group. A database of the old kind isn't upgraded in place: you upgrade a new,
empty database and run a one-time import that reads a copy of the old one.

```bash
python -m app.cli import-legacy --from-url <old database>           # dry run
python -m app.cli import-legacy --from-url <old database> --apply   # import
```

`DATABASE_URL` is the new database, as for every other command, and it has to
be upgraded first (`python -m app.cli db upgrade`). The code is
`backend/app/adapters/sql/legacy_import.py`; the cutover in
[`deploy/README.md`](../deploy/README.md) (step 7) runs it on production.

## Which old databases it reads

Both layouts the old app had:

- **The Next.js app's** (Drizzle): Postgres enum types, timestamps without a
  time zone holding UTC, no `tenant_id`, and Auth.js's `accounts`, `sessions`
  and `verification_tokens`.
- **The Python app's** (its old Alembic track, `0001` and `0002`): the same
  tables with text enums, `timestamptz`, a text `tenant_id` (`local`) and
  `persona_id`, and its own `auth_sessions` and `magic_link_tokens`.

## What it carries, and what it doesn't

| Old (`public`) | New (`stax`) |
|---|---|
| every Stax table (users, lists, tasks, teams, jobs, payments, chores, projects, work days, roadmap and the rest) | the same table, every column the two share, with the same ids |
| the household scope (none, or `tenant_id` `local`) | Stax's Sane group (`STAX_GROUP`, slug `stax`, found or made) and persona `STAX_PERSONA_ID` |
| naive timestamps | read as UTC |
| an Auth.js `accounts` row for a person | `users.email_verified` set, so they count as having signed in before |
| `auth_sessions`, `magic_link_tokens`, and Auth.js's `sessions`, `accounts`, `verification_tokens` | not carried: everyone signs in again |
| uploaded photos | not in the database: keep `UPLOADS_PATH` pointing at the old folder, or copy it across |

People stay in Stax's own `users` table, and nobody is signed in afterwards.
Each person signs in again through Sane (Google or an emailed link) and is
linked to their Sane account the first time, by their email.

Ids are kept as they were (the old ones are UUIDv4 or text), so every link
between rows still holds, including the task ids inside day sheets, payments
and claims. Rows made after the move get UUIDv7 ids.

## How it behaves

- **Dry run by default.** Without `--apply` it reports what it would do and
  rolls back. `--dry-run` says so explicitly.
- **One transaction, all or nothing.** `--apply` writes every row in one
  transaction. Each row goes in under its own savepoint, so a bad row is
  reported and the rest are still checked; if any row failed, the whole import
  rolls back and the command exits with status 1.
- **Safe to run again.** Every row is written with `ON CONFLICT DO NOTHING`, so
  a second run adds only what isn't there yet and reports the rest as already
  there. A row whose id isn't there but whose unique value (an email, say) is
  taken by another row counts as a failure.
- **One household.** It stops if the old rows hold more than one household
  scope.
- **Only reads the old database,** in a read-only transaction. Drop that copy
  yourself once you're happy with the new site.
- **Not on a demo.** It refuses to run with `DEMO=1`.
- **Two at once can't both write:** the second waits for the first's lock.

The report holds counts, ids and constraint names only. Email addresses in a
database error are masked as `x`, so the output can be shared.

```
Stax legacy import: DRY RUN
Old database: postgresql+asyncpg://stax:***@db:5432/stax_legacy
This database: postgresql+asyncpg://stax:***@db:5432/stax

From: database "stax_legacy" (Next.js layout, Drizzle)
Into: Stax's group "stax" (made by this import), persona "default"

table                   old    new  already  failed
settings                  1      1        0       0
users                     3      3        0       0
...
all                      32     32        0       0
Not carried (everyone signs in again): 2 accounts, 1 sessions, 1 verification_tokens
Uploaded files aren't in the database: copy the old UPLOADS_DIR to the new one by hand.

Dry run, rolled back: nothing was written. Run again with --apply.
```

The old database has to be a separate database: Sane's track and Stax's 0001
can't run on one that still holds the old tables, so `db upgrade` refuses it
with a pointer here.

## Rehearse on a copy first

Use a dump of the old database and the local dev Postgres. From the repo's
root:

```bash
docker compose -f deploy/compose.dev.yml up -d --wait
dev_psql() { docker compose -f deploy/compose.dev.yml exec -T db psql -v ON_ERROR_STOP=1 -U stax "$@"; }
dev_psql -d postgres -c 'CREATE DATABASE stax_legacy'
dev_psql -d postgres -c 'CREATE DATABASE stax_import_test'
gunzip -c <the old database's dump>.sql.gz | dev_psql -d stax_legacy

cd backend
export DATABASE_URL=postgresql://stax:stax@localhost:5432/stax_import_test
uv run python -m app.cli db upgrade
uv run python -m app.cli import-legacy --from-url postgresql://stax:stax@localhost:5432/stax_legacy
uv run python -m app.cli import-legacy --from-url postgresql://stax:stax@localhost:5432/stax_legacy --apply
```

The commands need Sane's keys as for any other run (`SECRET_KEY`,
`CONNECTIONS_MASTER_KEY`, through `scripts/with-secrets.sh` or exported).

## Tests

`backend/tests/test_import_legacy.py` runs it on fixtures of both layouts
(`backend/tests/fixtures/legacy_*.sql`), with the same fictional household:
a dry run, both imports, a second run, a failing row with its email masked,
two households, and the refusals.
