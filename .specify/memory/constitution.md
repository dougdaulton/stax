<!--
AMENDMENT 1.0.2 (2026-07-10, PATCH): Repo-wide site-layout restructure — path-only, no
  principle/gate/deviation semantics change (hence PATCH). Fleet-standard websites/prime +
  websites/demo layout (2026-07-09 wave, on top of the 2026-07-07 versions/poc+sane wave):
  - App code + build/deploy config moved from versions/poc/ → websites/prime/poc/; the
    sane-base placeholder moved from versions/sane/ → websites/prime/sane/.
  - websites/demo/ added as the demo.stax.team subdomain: deploy config only
    (docker-compose.demo.yml, .env.demo.example, README.md runbook, relocated from
    DEMO.md), build context points back at websites/prime/poc/ — not a separate
    codebase.
  - .gitignore split: root keeps only truly repo-wide ignores (.DS_Store, *.pem,
    npm-debug.log*); per-site ignores moved to websites/prime/poc/.gitignore and the
    new websites/demo/.gitignore.
  - "Delivery posture" paragraph below updated to the new paths. All other charter
    content unchanged.
  - Verified: grepped app source for hardcoded root-relative path assumptions
    (process.cwd(), __dirname, path.resolve() — none problematic, all self-relative
    or env-driven); confirmed Dockerfile/docker-compose/tsconfig/drizzle.config.ts
    all resolve relative to their own file location; `npm run typecheck` clean from
    the new location. Moved via git rename detection (100% similarity), not delete+add.

AMENDMENT 1.0.1 (2026-07-06, PATCH): Canon re-derive v2.4.0 → v2.5.0 (P96 drift-guard).
  All additive; no Stax principle, gate, or deviation semantics change (hence PATCH).
  - v2.5.0 delta, inherited by default: P97 (three-metric observability — agent / group /
    wall-clock; core-observability.md); P98 (agent-repo ownership — owner_agent, already set
    in stax-definition.yaml → Stax self-owned); P99 (the Waterfall Gate: test → integrate →
    lock; core-method.md); P80 replaced (private comms engine tortu-mcp/mcps/comms + a public
    GitHub phase). New Core docs: core-method.md (6D lifecycle + work-unit hierarchy + Gate),
    core-observability.md.
  - stax-definition.yaml: derived_from bumped v2.4.0 → v2.5.0 (def v1.1); owner_agent re-noted
    as P98. Inheritance section below re-pointed to v2.5.0 / 99 principles + new doc list.
  - Verify: tortu-brain/scripts/check-drift.py --charter charter/stax-definition.yaml
    --canon tortu-tools/tortu-brain/core/core-constitution.md → expect DRIFT-GUARD: OK.

SYNC IMPACT REPORT
==================
Version change: (blank spec-kit template, unratified) → 1.0.0 (DRAFT — pending owner ratification)
Rationale: First concrete Stax charter. Replaces the unfilled constitution-template.md
placeholder with a real charter deriving from tortu-brain core-constitution v2.4.0
(RATIFIED, 96 principles) per Principle 95 (spec-kit-per-repo) and 96 (charter drift-guard).
The charter/stax-definition.yaml machine facts already pin derived_from: v2.4.0; this
document is the missing narrative half.

STATUS: RATIFIED 2026-07-05 (decisions set stax/1). Owner rulings applied: charter ratified;
DEV-1 stack deviation blessed as interim (retires on the sane-core migration);
data_classification → sensitive; Layer-A compliance deferred to the sane-core migration;
shipped work grandfathered (new work goes through spec-kit). Test posture (DEV-2) routes
through the tortu-mcp build server — profile wording confirmed via stax/1 cycle 2.

Modified principles (template → charter):
  - [PRINCIPLE_1_NAME] → I. Mobile-First Worker Experience (NON-NEGOTIABLE)
  - [PRINCIPLE_2_NAME] → II. Invite-Only, Least-Privilege Access
  - [PRINCIPLE_3_NAME] → III. Assignment Integrity (master + linked copy)
  - [PRINCIPLE_4_NAME] → IV. Fictional-Safe Demo Isolation
  - [PRINCIPLE_5_NAME] → V. Data Portability & Audited Provenance
  - (added) VI. Ship Vertically, Gate Every Feature

Added sections:
  - Inheritance & Upstream Canon (+ Authority Clause)
  - Platform & Stack Constraints (with recorded deviations)
  - Development Workflow & Quality Gates (with recorded test-posture deviation)
  - Compliance & Release Certification
  - Governance

Recorded deviations from canon (each flagged in decisions set stax/1 for owner ruling):
  - Stack: self-contained Next.js app using Auth.js v5 (NextAuth) + server actions,
    no separate FastAPI backend / OpenAPI seam. Canon core-stack-frontend forbids
    NextAuth (backend owns session). Interim, pending the planned sane-core migration.
  - Test posture: gates on `tsc --noEmit` + `next build`; the verify→push loop is
    delegated to Doug's repo-tools. Canon VII / Principle 60 mandate Test-First ≥80%.
  - Accessibility: design pass targets WCAG 2.1 AA; canon gate (v2.3) is AAA.

Templates requiring updates:
  - ⚠️ .specify/templates/plan-template.md — Constitution Check gate not yet wired to
    these principles (follow-up; Mytheon did this same-commit — deferred here pending
    ratification so we don't wire gates that may change).
  - ✅ charter/stax-constitution.md — reduced to a pointer at this canonical charter.
  - ✅ charter/stax-definition.yaml — machine facts; unchanged values, changelog noted.

Follow-up TODOs:
  - TODO(ratify): owner ratifies or amends via decisions set stax/1.
  - TODO(specs-backfill): decide whether shipped features (Projects epic, demo) get
    retroactive specs/ or are grandfathered; new work goes through spec-kit regardless.
  - TODO(sane-migration): on migration to sane-core, re-derive stack + design_review to
    the sane app profile and retire the stack deviation.
-->

# Stax Constitution

## Inheritance & Upstream Canon

This constitution is Stax's **charter** — a downstream **instance** of the **Tortu Root
Constitution v2.5.0 (RATIFIED)**, `tortu-brain/core/core-constitution.md` (99 principles;
local checkout `~/AOF/work/projects/tortu-tools/tortu-brain`) — and its Core companion docs
(`core-stack-frontend.md`, `core-compliance.md`, `core-release-certification.md`,
`core-session-handoff.md`, `core-method.md`, `core-observability.md`, `core-basis.md`,
`core-blacklist.yaml`, `core-memory.md`). **All 99 principles and the Core docs are inherited
by default.** They are firm defaults, not rigid
mandates: where Stax deviates or defers, it does so **explicitly and on the record** here or
in an ADR — never by silent omission (canon Governance clause + Principle 36, 45). Charters
are instances, never forks.

**Authority Clause.** For all machine-actionable project variables,
`charter/stax-definition.yaml` — instantiating the root schema `core-definition.yaml` v2.0
and pinning the canon via `derived_from: v2.5.0` — is the authoritative and sacrosanct source
(Principle 36). This document is narrative and defers to it: it states no variable values,
and the definition contains no narrative.

The Core Principles below are Stax's **project-specific** constraints layered on the canon.
Everything else in the canon applies by inheritance without being restated: docs-before-code
(35), no-silent-changes (45), confirm-before-acting (44), complete-artifacts-at-release-gate
(52), UUID-keyed provenance (28), least-privilege (32), secrets-in-env (31), Markdown-canonical
(22), backups/DR (24), the agentic-development principles (83–99 — worktree isolation, subagents,
context economy, deterministic enforcement, the agent loop, design review, CI, compounding
engineering, build-for-agents, agentic search, autonomy dial, spec-kit-per-repo — this repo's
`.specify/` is the P95 evidence — the charter drift-guard, three-metric observability (P97),
agent-repo ownership (P98 — Stax self-owned), and the Waterfall Gate test→integrate→lock (P99)).

## Core Principles

### I. Mobile-First Worker Experience (NON-NEGOTIABLE)

Stax is used in the field on phones. Every worker-facing capability — the job board,
check-off, the printable checklist, work-day invites, the calendar — MUST be designed and
shipped mobile-complete before it is claimed done. No destination may be unreachable on a
phone; interactive targets MUST be comfortably tappable. Admin-heavy authoring MAY be
desktop-primary, but anything a crew member or family member does at a job site MUST work on
a phone-sized PWA first.

**Rationale:** The people doing the work aren't at a desk. A feature that only works on
desktop has not shipped for the person it's for. (This is why the nav gained a mobile
overflow sheet and the calendar a phone agenda view.)

### II. Invite-Only, Least-Privilege Access

Household data is private by default. Sign-in is invite-only (existing user, OWNER_EMAIL, or
a pending invite). Roles (`admin` / `captain` / `member`) are scoped: members see only work
assigned to them and projects they belong to; captains direct their teams; admins own the
master list. No query may widen a member's visibility beyond their assignments and
memberships. (Canon 32 least-privilege.)

**Rationale:** This is a family + hired-help tool that may include minors. Access minimalism
is a safety property, not a preference.

### III. Assignment Integrity (master + linked copy)

The assignment model is a domain invariant: assigning a master task creates a **linked worker
copy** (`sourceTaskId`), and worker-side status changes **mirror back** to the master without
ever moving it backward from a terminal state (done/verified/paid). Any feature that touches
task state MUST preserve this — master and copy must never diverge silently. (Canon 28
provenance, 45 no-silent-changes.)

**Rationale:** Earnings, review, and worker boards all read from this relationship. Break the
invariant and the money and the history stop agreeing.

### IV. Fictional-Safe Demo Isolation

The portfolio demo (`DEMO=1`) MUST never weaken production. The demo login and seeder are
hard-gated on the flag and inert without it; all demo data is entirely fictional (no real
names, emails, or PII); the demo runs on an isolated database, volume, and subdomain and
never shares state with production. (Canon 31 secrets-in-env, 32 least-privilege.)

**Rationale:** A demo is a public surface. It earns trust only if it demonstrably cannot leak
real data or open a hole in prod.

### V. Data Portability & Audited Provenance

Users' work is theirs. Meaningful mutations are audit-logged; primary keys are UUIDs (canon
28); a person's tasks are exportable (the printable checklist is the first mechanism, broader
export is a standing value). No data flow may be designed to require lock-in to keep users.
(Canon 19 no lock-in, 22 Markdown-canonical for docs, 28 provenance.)

### VI. Ship Vertically, Gate Every Feature

Work ships one vertical feature at a time, each verified before it lands: TypeScript
type-check and a production build MUST be green, and the change carries no placeholders at the
release gate (canon 52). A running post-deploy check list (`_inbox/DEPLOY-CHECKLIST.md`) is
the release-evidence habit; data migrations are additive and idempotent where they touch
existing rows. (Canon 35–38 spec-first delivery, 52 complete-artifacts, 90 automated
verification.)

## Platform & Stack Constraints

**Current stack (self-contained app):** Next.js 15 (App Router, standalone output) / React 19
/ TypeScript strict / Tailwind 4; Drizzle ORM + PostgreSQL 16 (migrations self-apply on boot);
**Auth.js v5** (database session strategy; Google OAuth + Resend magic link); Serwist PWA;
Docker Compose + Traefik on a DigitalOcean droplet. UUID primary keys.

**Recorded deviation from canon (DEV-1, blessed as interim — decisions stax/1):** Canon
`core-stack-frontend.md` (Principle 33) expects a separate FastAPI backend that owns the
session, a generated OpenAPI client seam, and **no NextAuth/Lucia**. Stax is instead a
single Next.js app using Auth.js (NextAuth) and server actions, with no separate backend.
This is an **interim** posture: Stax is planned to migrate atop **sane-core** (per Doug,
2026-07-04), at which point the stack, session ownership, and `design_review` converge to the
Sane app profile and this deviation retires. Until then it is recorded here, not silent.

**Recorded deviation (DEV-3):** Accessibility target is currently **WCAG 2.1 AA** (the design
pass raised text contrast to AA); the canon gate (v2.3) is **AAA**. Closing to AAA is a
tracked follow-up.

## Development Workflow & Quality Gates

**Spec-first delivery (canon 35–38):** docs before code — specify → (clarify) → plan → tasks
→ implement, one shippable feature at a time. `.specify/` is the in-repo spec-kit evidence
(Principle 95). Shipped work predating this charter (the Projects epic, the demo instance) is
**grandfathered** (owner ruling, stax/1) — no retroactive `specs/`; **new** features go through
the full loop.

**Pre-commit gates (current):**
1. `tsc --noEmit` passes (TypeScript strict, no `any`).
2. `next build` passes (production build green).
3. No placeholders at the release gate (canon 52); migrations additive + idempotent.
4. Design-review gate (canon 88) for user-facing surfaces — design-critique +
   accessibility-review + ux-copy — declared `design_review: required`.

**Recorded deviation from canon (DEV-2 — decisions stax/1):** Canon Principle VII / 60 mandate
**Test-First development with ≥80% coverage (100% auth-adjacent)**. Stax ships no in-repo test
suite; verification runs through the **tortu-mcp `build` server** (the "repo tools" —
repo-sweep + git/job tools driven by a *blessed command profile* in `~/.tortu/repos.toml`),
**not** per-repo scaffolding. Today that profile is empty, so the effective gate is
`tsc --noEmit` + `next build`; a human-blessed Stax build profile is the mechanism to grow it
toward the canon bar. Recorded as an interim deviation until that profile carries a real suite.

**Delivery posture:** `delivery: manual` — CI/checks verify, a human ships. Site layout:
`websites/prime/` is the root-domain site (its app code + compose files live under
`websites/prime/poc/`; `websites/prime/sane/` is an empty placeholder for a future
sane-base migration, not wired up); `websites/demo/` is the `demo.stax.team` subdomain
— deploy config only (build context points back at `websites/prime/poc/`), not a
separate codebase. Deploy is `cd /opt/stax/websites/prime/poc && bash deploy/update.sh`
(prod) and the separate `websites/demo/docker-compose.demo.yml` bring-up for the demo.
Never deploy dirty code; never rewrite `main` history.

## Compliance & Release Certification

Per canon Principles 81–82 and `core-compliance.md` / `core-release-certification.md`, the
compliance vetting gate is mandatory and its outcome recorded here (preliminary; items marked
⚠️ need owner confirmation via decisions stax/1):

- **Layer A — Product / Organizational.** Stax is a private household tool holding member
  names, emails, and payment handles, and **may include minors** (kids doing chores) — hence
  `data_classification: sensitive` (owner ruling, stax/1). Formal Layer-A targets
  (GDPR/CCPA + COPPA-style children's-data) are **deferred to the sane-core migration**
  (owner ruling), where Stax inherits the Sane compliance posture; `product_org: [none]`
  until then. No PHI; **PCI: out of scope by design** (payment handles only — Stax never
  processes card data; money moves out-of-band via Venmo/CashApp/etc.).
- **Layer B — Repo / Release.** Definition declares `repo_release: [OpenSSF, CodeQL,
  secrets-scanning]`. These pipelines are **declared targets, not yet wired** — implementation
  is the follow-up; the declaration is the gate.
- **Layer C — Infrastructure & Supply Chain.** Self-hosted (droplet). On the planned
  sane-core migration, Stax inherits the Sane base baseline and proves only its delta;
  `infra_supply: [none]` until then.

## Governance

This constitution supersedes ad-hoc decisions in individual `specs/`, `plan.md`, or `tasks.md`
files. When a plan conflicts with a principle here, the principle wins; the plan is revised or
the constitution is amended first.

**Inheritance & deterministic read (canon Governance clause):** This charter is an instance of
`core-constitution.md`, not a fork. Any ratification or amendment MUST first **deterministically
read** the upstream canon (`tortu-brain/core/core-constitution.md` at the version pinned by
`derived_from` in `charter/stax-definition.yaml`, plus the core-* docs) and all
`~/.claude/rules/*.md`, and cite them. A deviation is valid only when stated explicitly here or
in an ADR. Amendments that change a machine-actionable value update `stax-definition.yaml`,
validated fail-closed against `core-definition.yaml`. This charter MUST NOT lag the canon
(P96): when the root bumps, the charter is re-derived deliberately and on the record.

**Amendment procedure:**
1. Open a PR updating `.specify/memory/constitution.md` with a refreshed Sync Impact Report.
2. Identify every dependent template/spec/doc and update them in the same PR or open TODOs.
3. Approval requires the project owner; major (breaking) amendments require explicit owner
   confirmation.

**Versioning policy (this document):** MAJOR = remove/redefine/invert a principle or remove a
section; MINOR = add a principle/section or materially expand one; PATCH = clarifications and
non-semantic refinements.

**Compliance review:** every PR states which principles it touches and that it remains
compliant; `/speckit.plan` runs the Constitution Check gate; `/speckit.analyze` flags drift.

**Runtime development guidance:** see `CLAUDE.md` (repo root) and `~/.claude/CLAUDE.md` +
`~/.claude/rules/*.md` for the global house rules this charter extends rather than replaces.

**Version**: 1.0.2 (RATIFIED) | **Ratified**: 2026-07-05 | **Last Amended**: 2026-07-10
| **Inherits**: tortu-brain core-constitution v2.5.0 (RATIFIED), pinned via
`charter/stax-definition.yaml` `derived_from`
