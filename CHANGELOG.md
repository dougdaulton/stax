# Changelog

Notable changes to Stax. Each entry names the commit number (`YY.RN.CN`) it
landed in. Stax has no tagged release yet; everything below is on `main`.
History before the import is in [`docs/HISTORY.md`](docs/HISTORY.md).

## Unreleased (26.00)

### Added

- The README standard: new README, features list, screenshots page, logo,
  security and contributing guides, and this changelog (26.00.053).
- Sane's CI gates on every pull request: security, licences, tenant isolation
  and accessibility (26.00.031).
- Images publish only after Sane's release gate passes (26.00.029).
- Stax's running costs, declared for Sane's costs plugin (26.00.027).
- An importer for a Stax database from before Sane (26.00.033).
- Screens and API errors read their words from string files; Spanish and
  French machine translations (26.00.022).

### Changed

- Secrets come from one 1Password item per environment (26.00.047).
- Sign-in runs through Sane; household roles map onto Sane memberships
  (26.00.044).
- The Anthropic key is a Sane Connection, stored encrypted (26.00.045).
- Stax's tables moved into their own `stax` schema on sane-core (26.00.015).
- The API runs on sane-core 1.1.0a3 (26.00.014).

### Fixed

- sane-core installs from the public Sane repo with no deploy key
  (26.00.050).
- `www.stax.team` redirects to `stax.team` (26.00.049).
- Google sign-in returns to `stax.team`, not `localhost` (26.00.048).
- The screens the accessibility gate scans meet WCAG AA (26.00.013).

## 26.00.012: imported from stax-alpha

Stax moved here from the private `dougdaulton/stax-alpha`; see
[`docs/HISTORY.md`](docs/HISTORY.md).
