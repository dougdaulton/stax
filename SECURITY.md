# Security policy

## Reporting a vulnerability

Please report security problems privately, not in a public issue.

Use GitHub's private reporting: open the
[Security tab](https://github.com/dougdaulton/stax/security) of this repo and
choose **Report a vulnerability**. Include what you found, how to reproduce
it, and which commit you tested.

You should hear back within a week. Once a fix is out, the advisory is
published with credit to you unless you'd rather stay anonymous.

Problems in sign-in, sessions or other parts that come from Sane belong to
[tortu-ai/sane](https://github.com/tortu-ai/sane/security); report them there
if you can tell, or here if you can't.

## Supported versions

Stax is in alpha. Only `main` gets security fixes.

## How Stax checks itself

Every pull request runs secret scanning (gitleaks), Semgrep, pip-audit,
pnpm audit and tenant-isolation tests; images publish only after a Trivy scan.
A high or critical finding fails the check. Details are in
[`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md#how-its-checked).

Stax never stores bank details: only each person's preferred payment method
and handle.
