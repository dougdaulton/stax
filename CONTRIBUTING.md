# Contributing to Stax

Stax is a household tool built and run by one person, so changes are reviewed
with that in mind.

- **Bugs and ideas:** open an issue. Security problems go through
  [SECURITY.md](SECURITY.md), never a public issue.
- **Pull requests:** open an issue first, so we can agree the change fits
  before you spend time on it.
- **Data:** use the demo's fictional household for tests, screenshots and
  examples. Never real names, emails, addresses or payment handles.

## Run the checks

```bash
scripts/dev.sh
```

```bash
scripts/test.sh --postgres --e2e
```

`scripts/test.sh` runs what CI runs. Setup and secrets are in
[`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md).

## Commits and pull requests

- **Numbering:** every commit and pull request title starts with
  `YY.RN.CN`: the year, the release number (`00` before the first public
  release) and the commit number, three digits, continuing from `main`
  (for example `26.00.053`).
- **One pull request, one commit:** pull requests are squash-merged, so the
  title and description are the final commit message.
- **Description:** short `* ` bullets, one point per line.
- **Specs:** larger features go through GitHub Spec Kit (`.specify/`, `specs/`).
- **Secrets:** never commit any. CI fails on a committed `.env*` value.
