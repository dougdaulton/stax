"""Tests for the secrets switch. Run: python3 -m unittest discover -s scripts/secrets"""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


run = _load("secrets_run", HERE / "run.py")
onepassword = _load("secrets_onepassword", HERE / "providers" / "onepassword.py")

TEMPLATE = """\
SECRETS_PROVIDER=env
SECRETS_APP=demoapp
APP_ENV=dev
OP_VAULT=
# a comment line
API_KEY=
DB_PASSWORD=   # op: POSTGRES_PASSWORD
EXTRA_KEY=     # optional
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / ".env.example").write_text(TEMPLATE)

    def tearDown(self):
        self.tmp.cleanup()

    def write_env(self, text: str):
        (self.root / ".env").write_text(text)


class ParseTests(Base):
    def test_hints_and_values(self):
        entries = {e.key: e for e in run.parse(self.root / ".env.example")}
        self.assertEqual(entries["SECRETS_APP"].value, "demoapp")
        self.assertEqual(entries["DB_PASSWORD"].value, "")
        self.assertEqual(entries["DB_PASSWORD"].op_hint, "POSTGRES_PASSWORD")
        self.assertTrue(entries["EXTRA_KEY"].optional)
        self.assertFalse(entries["API_KEY"].optional)

    def test_quoted_value_keeps_hash(self):
        self.write_env('API_KEY="abc #123"  # a note\n')
        self.assertEqual(run.parse(self.root / ".env")[0].value, "abc #123")


class EnvProviderTests(Base):
    def test_values_come_from_dot_env(self):
        self.write_env("API_KEY=from-file\nDB_PASSWORD=pw\n")
        env, cmd = run.build(self.root, ["app"], {"PATH": "/bin"})
        self.assertEqual(cmd, ["app"])
        self.assertEqual(env["API_KEY"], "from-file")
        self.assertEqual(env["DB_PASSWORD"], "pw")
        self.assertEqual(env["APP_ENV"], "dev")
        self.assertNotIn("EXTRA_KEY", env)

    def test_environment_beats_dot_env(self):
        self.write_env("API_KEY=from-file\n")
        env, _ = run.build(self.root, ["app"], {"API_KEY": "from-env"})
        self.assertEqual(env["API_KEY"], "from-env")

    def test_no_dot_env_still_runs(self):
        env, cmd = run.build(self.root, ["app"], {})
        self.assertEqual(cmd, ["app"])
        self.assertNotIn("API_KEY", env)

    def test_unknown_provider_is_refused(self):
        self.write_env("SECRETS_PROVIDER=keepass\n")
        with self.assertRaises(SystemExit) as ctx:
            run.build(self.root, ["app"], {})
        self.assertIn("1password", str(ctx.exception))


class OnePasswordProviderTests(Base):
    def keys(self):
        return [e for e in run.parse(self.root / ".env.example") if e.key not in run.SETTINGS]

    def settings(self, **over):
        return {"SECRETS_APP": "demoapp", "APP_ENV": "prod", "OP_VAULT": "vaultid123", **over}

    def test_references_name_the_field_by_label(self):
        seen = []

        def labels(vault, item):
            seen.append((vault, item))
            return {"API_KEY", "POSTGRES_PASSWORD", "EXTRA_KEY"}

        env, cmd = onepassword.prepare(
            self.keys(), self.settings(), ["app", "--flag"], labels=labels, which=lambda n: "op"
        )
        self.assertEqual(seen, [("vaultid123", "demoapp-prod")])
        self.assertEqual(cmd, ["op", "run", "--", "app", "--flag"])
        self.assertEqual(env["API_KEY"], "op://vaultid123/demoapp-prod/API_KEY")
        self.assertEqual(env["DB_PASSWORD"], "op://vaultid123/demoapp-prod/POSTGRES_PASSWORD")
        self.assertEqual(env["EXTRA_KEY"], "op://vaultid123/demoapp-prod/EXTRA_KEY")

    def test_optional_key_skipped_when_the_item_has_no_field(self):
        env, _ = onepassword.prepare(
            self.keys(),
            self.settings(),
            ["app"],
            labels=lambda v, i: {"API_KEY", "POSTGRES_PASSWORD"},
            which=lambda n: "op",
        )
        self.assertNotIn("EXTRA_KEY", env)
        self.assertIn("API_KEY", env)

    def test_missing_required_field_names_the_labels(self):
        with self.assertRaises(SystemExit) as ctx:
            onepassword.prepare(
                self.keys(), self.settings(), ["app"], labels=lambda v, i: set(), which=lambda n: "op"
            )
        self.assertIn("demoapp-prod", str(ctx.exception))
        self.assertIn("API_KEY, POSTGRES_PASSWORD", str(ctx.exception))
        self.assertNotIn("EXTRA_KEY", str(ctx.exception))

    def test_labels_keep_names_and_drop_values(self):
        item = {
            "fields": [
                {"label": "API_KEY", "value": "s3cret", "section": {"label": "OTHER KEYS"}},
                {"label": "EMPTY", "value": ""},
                {"label": "notesPlain"},
            ]
        }
        done = mock.Mock(returncode=0, stdout=json.dumps(item))
        with mock.patch.object(onepassword.subprocess, "run", return_value=done) as run_op:
            self.assertEqual(onepassword.filled_labels("v1", "demoapp-prod"), {"API_KEY"})
        self.assertEqual(
            run_op.call_args.args[0],
            ["op", "item", "get", "demoapp-prod", "--vault", "v1", "--format", "json"],
        )
        failed = mock.Mock(returncode=1, stdout="", stderr="isn't an item")
        with mock.patch.object(onepassword.subprocess, "run", return_value=failed):
            with self.assertRaises(SystemExit) as ctx:
                onepassword.filled_labels("v1", "demoapp-prod")
        self.assertNotIn("s3cret", str(ctx.exception))

    def test_needs_vault_and_cli(self):
        with self.assertRaises(SystemExit):
            onepassword.prepare(self.keys(), self.settings(OP_VAULT=""), ["app"])
        with self.assertRaises(SystemExit):
            onepassword.prepare(self.keys(), self.settings(), ["app"], which=lambda n: None)

    def test_values_in_dot_env_are_not_fetched(self):
        self.write_env("SECRETS_PROVIDER=1password\nOP_VAULT=v1\nAPI_KEY=local\n")
        provider = run.load_provider("1password")
        real = provider.prepare

        def offline(keys, settings, command):
            return real(
                keys, settings, command, labels=lambda v, i: {"POSTGRES_PASSWORD"}, which=lambda n: "op"
            )

        with mock.patch.object(provider, "prepare", offline), mock.patch.object(
            run, "load_provider", lambda name: provider
        ):
            env, cmd = run.build(self.root, ["app"], {})
        self.assertEqual(env["API_KEY"], "local")
        self.assertEqual(env["DB_PASSWORD"], "op://v1/demoapp-dev/POSTGRES_PASSWORD")
        self.assertEqual(cmd[:3], ["op", "run", "--"])


if __name__ == "__main__":
    unittest.main()
