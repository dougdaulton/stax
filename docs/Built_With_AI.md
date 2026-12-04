# Built with AI

I build Stax with AI coding agents, and I want to be plain about how.

## What the history shows

- Three commits on `main` carry a `Co-Authored-By: Claude` trailer. The rest of
  `main` doesn't record which tools wrote it; the handoff notes in `_inbox/`
  show agents did much of the work.
- The repo runs on GitHub Spec Kit (`.specify/`), set up for Claude Code, with a
  charter in `charter/` that sets the rules every change follows.
- Every commit on the branch that moved Stax to a Python backend (December
  2026) carries a `Co-Authored-By: Claude` trailer.

## How that branch was made

Claude Code wrote it at my direction. I made the calls; it did the work and
reported back:

1. I asked for all of the logic to move into Python, with the screens left to
   the frontend library, and for it to be ready to move onto Sane later.
2. I said yes to installing the existing packages to build and check the
   screens.
3. I picked the license (Apache-2.0), ruled on where the Sane App Dev Standard
   and this repo disagreed, and designed the secrets switch: one committed
   template, a git-ignored `.env`, and a setting that picks the file or a
   password manager.

## How I check it

I don't take an agent's word that something works. Every pull request runs the
checks in the [README](../README.md#is-it-right-how-its-checked): unit and API
tests on SQLite and Postgres, a migration check that converts a copy of the old
database's schema and data, browser smoke tests against the demo, and Docker
builds.

What CI can't check (Google sign-in, email delivery, push notifications on a
real phone, iMessage, the live assistant, a real deploy) stays my job, and the
pull request says which of those were tested.
