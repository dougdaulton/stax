# History

This repository starts with one large import commit. This page explains
where the code came from and why its earlier history is not here.

## Where the code came from

Stax was built from June to December 2026 in the private repository
`dougdaulton/stax-alpha` (called `dougdaulton/stax` until 3 December 2026).

The import commit copies the tree of `stax-alpha` at commit `cb8a9c9`
(3 December 2026), file for file, with two changes:

- `_inbox/`, the working notes and handoffs between agents and servers, is
  left out;
- the owner's email address is taken out of `SPEC.md`.

Some milestones from that history:

| When | What |
|------|------|
| June 2026 | Core tasks: quick-add, recurrence, the master list, chores and allowance, the Family circle |
| June 2026 | Projects, work days and hired crew |
| July 2026 | The live demo at demo.stax.team |
| December 2026 | All logic moved into a Python API; the Sane App Dev Standard layout, CI and secrets switch; nightly demo reset, scripted assistant and an assistant eval |

## Why the history was left behind

The old history and the folder above hold things that should not go
public: personal email addresses and server notes. A fresh start was
chosen, so that nothing private can surface from an old commit later.

The full history is kept, unchanged, in the private
`dougdaulton/stax-alpha` repository.

## What changed after the import

Changes after the import commit are ordinary commits and pull requests,
reviewed like any other change. See the git log.
