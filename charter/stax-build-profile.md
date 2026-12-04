# Stax — proposed tortu-mcp build profile (DEV-2)

Per the ratified charter (DEV-2, decisions `stax/1` → `route_and_draft`), Stax's verify/test
gate runs through the **tortu-mcp `build` server**, not per-repo test scaffolding. Today Stax's
registry entry has an **empty `commands` block** (`~/.tortu/repos.toml`), so nothing is blessed
and the gate is `tsc --noEmit` + `next build` run by hand.

This is the **proposed profile for you to bless** — I can't author it myself: `~/.tortu/repos.toml`
is outside this workspace, and per the registry rule blessing is a human act (scanning appends
entries with empty `commands`; it never blesses).

## What the profile must run

Stax's actual gate (both already green in this repo):

```sh
npx tsc --noEmit      # TypeScript strict typecheck  (npm script: typecheck)
npm run build         # Next.js production build
```

## Proposed `~/.tortu/repos.toml` change

Adapt the names to your existing command schema — if a shared `fe-build` / `test` profile
already runs tsc + a Next build **via npm** (Stax uses npm, not pnpm), just reference it:

```toml
# Option A — reference an existing npm-based frontend profile, if one matches:
# [[repos]] name = "stax"  ->  commands = ["fe-build"]

# Option B — a Stax-specific profile:
[[repos]]
name = "stax"
commands = ["stax-verify"]     # was: []

[commands.stax-verify]
cwd = "."
run = [
  "npx tsc --noEmit",
  "npm run build",
]
```

## Growth path

This profile is the seam toward the canon Test-First bar (Principle VII / 60): when a real
suite lands, extend `stax-verify` (e.g. `npm test`, coverage gate) — the charter's DEV-2
deviation retires as coverage reaches the canon threshold, or fully on the sane-core migration.
