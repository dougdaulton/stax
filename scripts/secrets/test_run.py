"""Tests for the secrets switch. Run: python3 -m unittest discover -s scripts/secrets"""

from __future__ import annotations

import importlib.util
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
DB_PASSWORD=   # op: db/password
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
        self.assertEqual(entries["DB_PASSWORD"].op_hint, "db/password")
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

    def test_references_follow_the_naming_rule(self):
        env, cmd = onepassword.prepare(
            self.keys(),
            self.settings(),
            ["app", "--flag"],
            list_items=lambda vault: {"demoapp-prod-extra-key"},
            which=lambda name: "/usr/bin/op",
        )
        self.assertEqual(cmd, ["op", "run", "--", "app", "--flag"])
        self.assertEqual(env["API_KEY"], "op://vaultid123/demoapp-prod-api-key/credential")
        self.assertEqual(env["DB_PASSWORD"], "op://vaultid123/demoapp-prod-db/password")
        self.assertEqual(env["EXTRA_KEY"], "op://vaultid123/demoapp-prod-extra-key/credential")

    def test_optional_key_skipped_when_item_is_missing(self):
        env, _ = onepassword.prepare(
            self.keys(),
            self.settings(),
            ["app"],
            list_items=lambda vault: set(),
            which=lambda name: "/usr/bin/op",
        )
        self.assertNotIn("EXTRA_KEY", env)
        self.assertIn("API_KEY", env)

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
            return real(keys, settings, command, list_items=lambda v: set(), which=lambda n: "op")

        with mock.patch.object(provider, "prepare", offline), mock.patch.object(
            run, "load_provider", lambda name: provider
        ):
            env, cmd = run.build(self.root, ["app"], {})
        self.assertEqual(env["API_KEY"], "local")
        self.assertTrue(env["DB_PASSWORD"].startswith("op://v1/demoapp-dev-db/"))
        self.assertEqual(cmd[:3], ["op", "run", "--"])


if __name__ == "__main__":
    unittest.main()
