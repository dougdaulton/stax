# Deploying Stax to the server

Stax deploys by hand (Sane App Dev Standard, section 8: the shared deploy
workflow comes once the app needs it). These are the same steps that workflow
will run later: pull, migrate, up, health check.

Merging to `main` makes CI publish both images to GHCR, tagged with the merge
commit's SHA, after Sane's release gate (security checks and a Trivy scan of
both images) passes. The server pulls them; it doesn't build.

- **First time from this layout?** Do [the cutover](#first-deploy-from-this-layout-the-cutover)
  once. It moves production off the old Next.js-only stack onto the Python
  backend, keeps the database and photos, and rebuilds the demo.
- **Every deploy after that:** [Each deploy](#each-deploy).

All commands run on the server. It runs Traefik today, so every command below
includes `compose.traefik.yml` (production) or `compose.demo-traefik.yml`
(demo). When it moves to the shared Caddy, drop those files and use
`compose.demo-edge.yml` for the demo.

> The old `.github/workflows/deploy.yml` (ssh in, `git pull`, rebuild on push to
> `main`) is gone. Merging no longer deploys anything by itself.

## First deploy from this layout: the cutover

### 1. Before you pull: note what's running

The old stack's compose files disappear from `main` when this merges, so look
at it first.

```bash
docker ps --format '{{.Names}}\t{{.Label "com.docker.compose.project"}}\t{{.Status}}'
docker volume ls | grep -i -e stax -e poc
```

The old production stack ran from `/opt/stax/websites/prime/poc` with
`docker-compose.traefik.yml` (or `docker-compose.prod.yml`), so its compose
project is probably `poc` (`poc-web-1`, `poc-db-1`, `poc-backup-1`) and its
database volume `poc_pgdata`. The demo ran from `/opt/stax/websites/demo` as
project `stax-demo`. Use whatever names you see; the steps below say `poc-db-1`
and so on.

**If the old project is already called `stax`** (containers `stax-web-1`,
`stax-db-1`), the new stack has the same project name, so `prod up` would
replace the old `db` container, and the old volume may well be `stax_pgdata`.
Production's new volume is `stax_sane_pgdata` for that reason, so the copy in
step 7 never lands on the old data. And keep the old stack's compose file and
`.env` for rollback, because the old containers can't simply be started again:

```bash
old=$(docker inspect stax-db-1 --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}')
mkdir -p ~/stax-old && cp -a "$old"/*compose*.yml "$old"/.env ~/stax-old/ && chmod 600 ~/stax-old/.env
```

Note the old database's role and database name (the defaults were `stax` / `stax`):

```bash
docker exec poc-db-1 printenv POSTGRES_USER POSTGRES_DB
docker inspect poc-db-1 --format '{{range .Mounts}}{{.Name}}{{end}}'
```

The secrets the old app runs with (`AUTH_SECRET`, `POSTGRES_PASSWORD`,
`OWNER_EMAIL`, the Google client and the rest) go into the 1Password item
`stax-prod` for step 4, copied from the running containers and their env files.
From the old `/opt/stax/websites/prime/poc/.env`, keep the settings that aren't
secret to hand for step 5: `EMAIL_FROM`, `STAX_LAT`, `STAX_LON`, `SITE_ADDRESS`.

### 2. Back up the database and the photos

```bash
docker exec poc-db-1 sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' \
  | gzip > ~/stax-pre-cutover-$(date +%F).sql.gz
ls -l ~/stax-pre-cutover-*.sql.gz          # should be more than a few hundred bytes
tar czf ~/stax-uploads-pre-cutover-$(date +%F).tgz -C /opt/stax/websites/prime/poc uploads
```

### 3. Pull the code

```bash
cd /opt/stax
git checkout main && git pull
```

`git pull` doesn't touch the old `.env`, `uploads/` and `backups/` under
`websites/prime/poc/`: they're git-ignored, so they stay where they are.

### 4. Secrets: `/opt/stax/.env`

```bash
cp .env.example .env && chmod 600 .env
```

In `.env` set `SECRETS_PROVIDER=1password`, `APP_ENV=prod` and `OP_VAULT=<vault
ID>` (from `op vault list`), and leave every key empty. Each is fetched from
1Password when a command starts, from one item, `stax-prod`: each value is a
field whose label is the key's name (`op://<vault ID>/stax-prod/SECRET_KEY`).
Sections only group the fields:

| Section | Fields |
|---|---|
| SANE SECRETS | `SECRET_KEY`, `CONNECTIONS_MASTER_KEY`, `POSTGRES_PASSWORD`, `OWNER_EMAIL` |
| GOOGLE | `AUTH_GOOGLE_ID`, `AUTH_GOOGLE_SECRET` |
| VAPID | `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` |
| BLUE BUBBLES | `BLUEBUBBLES_URL`, `BLUEBUBBLES_PASSWORD`, `BLUEBUBBLES_GROUP_GUID` |
| OTHER KEYS | `AUTH_SECRET`, `RESEND_API_KEY`, `ANTHROPIC_API_KEY`, `ENCRYPTION_KEY`, ... |

The four in SANE SECRETS are required: a command stops, naming the missing
labels, without them. Every other field is optional: leave it out of the item
and that feature is off.

- `AUTH_SECRET` is the old app's (and `ENCRYPTION_KEY`, only if that was set):
  an Anthropic key saved on the Settings page is encrypted with it. On first
  start the backend moves that key into its Sane Connection (or takes
  `ANTHROPIC_API_KEY`, if set), and from then on reads it only from there.
  Without it the backend still starts, logs that the old key can't be read,
  and an admin saves the key again on Settings.
- `SECRET_KEY` and `CONNECTIONS_MASTER_KEY` are new (Sane's). Sane won't start
  without them. Generate `SECRET_KEY` with
  `python3 -c "import secrets; print(secrets.token_urlsafe(48))"` and
  `CONNECTIONS_MASTER_KEY` with
  `python3 -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"`. `CONNECTIONS_MASTER_KEY` encrypts the Anthropic key: keep a copy
  in 1Password, because a new one means saving the key on Settings again.
- `POSTGRES_PASSWORD` **must be the old database's password**: the copied
  volume keeps it.
- `VAPID_*` must be the old pair, or every phone has to turn notifications on
  again.
- The Google OAuth client is the existing one. The callback path is unchanged
  (`/api/auth/callback/google`), so nothing changes in Google's console.
- The server needs the `op` CLI and a read-only service account token in
  `OP_SERVICE_ACCOUNT_TOKEN` (root-owned, mode 600, outside the repo).

Without 1Password, keep `SECRETS_PROVIDER=env` and write the values into `.env`
instead.

### 5. Settings that aren't secret: `/opt/stax/deploy/.env`

Compose reads this file on its own; it's git-ignored. Use the values from step 1:

```bash
cat > deploy/.env <<'EOF'
SITE_ADDRESS=stax.team
PGDATA_VOLUME=stax_sane_pgdata
UPLOADS_PATH=/opt/stax/websites/prime/poc/uploads
POSTGRES_USER=stax
POSTGRES_DB=stax
STAX_TIMEZONE=America/Los_Angeles
EMAIL_FROM=Stax <noreply@stax.team>
VAPID_SUBJECT=mailto:<an address you read>
STAX_LAT=
STAX_LON=
EOF
```

- `PGDATA_VOLUME` names the volume production's Postgres uses. Step 7 copies the
  old data into `stax_sane_pgdata` and leaves the old volume untouched, so you
  can roll back. It must not be the old volume's name.
- `UPLOADS_PATH` points the backend at the old app's photo folder, so every
  existing photo still opens. The backend runs as uid 1000, the same owner the
  old app used for that folder.
- `STAX_TIMEZONE` decides what "today" is for due dates and lateness. The old
  container ran in UTC; set the household's zone.
- `EMAIL_FROM` and `STAX_LAT`/`STAX_LON`: copy the old values.
- `VAPID_SUBJECT` is the contact address push services see. The old app had one
  written into its code; it's a setting now.

### 6. GHCR access and the images

If the GHCR packages are private, log in once with a token that can read
packages: `docker login ghcr.io -u dougdaulton`.

```bash
cd deploy
export IMAGE_TAG=<merge commit SHA>
prod() { ../scripts/with-secrets.sh docker compose -f compose.yml -f compose.prod.yml -f compose.traefik.yml "$@"; }
prod pull
```

### 7. Switch production over

Downtime starts here and lasts a minute or two.

```bash
cd /opt/stax/websites/prime/poc && docker compose -f docker-compose.traefik.yml stop   # or by name: docker stop poc-web-1 poc-backup-1 poc-db-1
cd /opt/stax/deploy
test "<old volume from step 1>" != stax_sane_pgdata && ! docker volume inspect stax_sane_pgdata >/dev/null 2>&1 && echo ok   # stop unless ok
docker volume create stax_sane_pgdata
docker run --rm -v <old volume from step 1>:/from:ro -v stax_sane_pgdata:/to alpine \
  sh -c 'cp -a /from/. /to/'
prod up -d db
# The copy's old database becomes stax_legacy; production gets a new, empty one.
prod exec -T db sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres \
  -c "ALTER DATABASE \"$POSTGRES_DB\" RENAME TO stax_legacy" -c "CREATE DATABASE \"$POSTGRES_DB\""'
prod run --rm migrate                        # Sane's track, then Stax's 0001, on the empty one
legacy() { prod run --rm migrate sh -c 'python -m app.cli import-legacy --from-url "${DATABASE_URL%/*}/stax_legacy" "$@"' legacy "$@"; }
legacy                                       # dry run: counts, problems, nothing written
legacy --apply                               # only once the dry run shows no problems
prod up -d
prod ps                                      # db, backend, frontend, backup up; backend healthy
```

(If the old compose files are already gone after `git pull`, stop the
containers by name, as in the comment.)

The old app's tables sit in `public`, and Stax's tables on Sane can't be made
in the same database (`db upgrade` refuses one that still holds them). So the
copied database is renamed `stax_legacy`, a new one is upgraded
(`python -m app.cli db upgrade`: Sane's tables in the `sane` schema, then
Stax's in the `stax` schema), and the one-time import reads `stax_legacy` and
writes the rows across. It only reads `stax_legacy`. A dry run is the default;
`--apply` writes everything in one transaction, or nothing if any row fails.
[`docs/Import_Legacy.md`](../docs/Import_Legacy.md) says what it carries and
how to rehearse it on a copy first. Leave the old containers stopped, not
removed, until you're happy (see Rollback); drop `stax_legacy` then too.

### 8. Switch the demo over

The demo uses the same images, its own project (`stax-demo`) and a fresh
database that seeds itself with the fictional Rivera household. It needs its
own Sane keys, never production's, from the 1Password item `stax-demo`
(`SECRET_KEY` and `CONNECTIONS_MASTER_KEY`, made the same way as production's).
Its database keeps the compose default password, so it doesn't go through the
secrets wrapper.

```bash
cd /opt/stax/websites/demo && docker compose -f docker-compose.demo.yml down   # the old demo, if its file is still there; else: docker rm -f stax-demo-web-1 stax-demo-db-1
cd /opt/stax/deploy
demo() { docker compose -f compose.yml -f compose.demo.yml -f compose.demo-traefik.yml "$@"; }
export BACKEND_IMAGE=ghcr.io/dougdaulton/stax-backend:$IMAGE_TAG
export FRONTEND_IMAGE=ghcr.io/dougdaulton/stax-frontend:$IMAGE_TAG
export SECRET_KEY="$(op read "op://<vault ID>/stax-demo/SECRET_KEY")"
export CONNECTIONS_MASTER_KEY="$(op read "op://<vault ID>/stax-demo/CONNECTIONS_MASTER_KEY")"
demo pull
demo up -d --remove-orphans
unset SECRET_KEY CONNECTIONS_MASTER_KEY
```

The old
demo volume (`stax-demo_pgdata_demo`) and `websites/demo/uploads-demo` are no
longer used; delete them when you like.

### 9. Check it

```bash
curl -fsS https://stax.team/api/v1/health        # {"status":"ok","version":...}
curl -fsS https://demo.stax.team/api/v1/health
```

Then in a browser:

- **The demo loads:** <https://demo.stax.team/login> shows "Explore the demo".
  "Enter as admin" opens the admin's Tasks; "Enter as" any crew member opens
  their Jobs.
- **Sign-in works:** at <https://stax.team>, sign in with Google or an email
  link as the owner. Everyone signs in once again, because the session cookie
  changed. Email links now open a "Finish signing in" page with one button.
- **Your data is there:** tasks, jobs, earnings, projects and work days look as
  before, and an old task photo opens.
- **Notifications:** Settings → Notifications still shows them on for your
  phone; assign yourself a test job and the push arrives.
- **Backups run:** `ls deploy/backups` shows a `stax-*.sql.gz` within a minute.

When all of that is fine, remove the old containers. Keep the old volume, the
step 2 dump and the uploads tarball for a while.

### Rollback (cutover)

```bash
prod down                                    # no -v: keeps stax_sane_pgdata
docker start poc-db-1 poc-web-1 poc-backup-1
```

If the old project was `stax` (step 1), its containers were replaced, so bring
it back from the saved files instead:
`docker compose -p stax --project-directory <old dir> --env-file ~/stax-old/.env -f ~/stax-old/<its compose file> up -d`.

The old volume was never touched, so the old app comes back as it was. Changes
made on the new app after the cutover aren't in it. (Photos uploaded after the
cutover are in the same folder, so they stay.)

## Each deploy

From `/opt/stax/deploy/`, after the change merges and CI has
published images for its SHA:

```bash
git -C /opt/stax pull
export IMAGE_TAG=<merge commit SHA>
prod() { ../scripts/with-secrets.sh docker compose -f compose.yml -f compose.prod.yml -f compose.traefik.yml "$@"; }
prod pull && prod up -d
curl -fsS https://stax.team/api/v1/health
```

Then the demo, as in step 8 (`demo pull && demo up -d`), and the checks in
step 9.

**Rollback:** run the same commands with the previous SHA. Migrations only go
forward, so if the bad release added one, restore from `deploy/backups/`
instead.

The demo's local, no-secrets mode is in [`../docs/DEMO.md`](../docs/DEMO.md).
