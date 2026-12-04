"""Stax's own strings: the .po files, and errors in the request's language."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
from babel.messages.pofile import read_po
from sane_core.i18n import add_catalog, is_machine_translated, translate, use_locale

from app.api.app import LOCALES
from app.api.errors import envelope
from app.domain.errors import UpstreamError

pytestmark = pytest.mark.anyio

APP = Path(__file__).resolve().parents[1] / "app"
PLACEHOLDER = re.compile(r"\{(\w+)\}")
# A key as the code writes it: in quotes, so prose that mentions one doesn't count.
KEY_IN_CODE = re.compile(r"""["'](stax\.[a-z_]+(?:\.[A-Za-z0-9_-]+)+)["']""")


def _strings(language: str) -> dict[str, str]:
    path = LOCALES / language / "LC_MESSAGES" / "stax.po"
    with Path(path).open("rb") as handle:
        return {str(m.id): str(m.string) for m in read_po(handle) if m.id}


def _code() -> dict[Path, str]:
    return {p: p.read_text() for p in sorted(APP.rglob("*.py"))}


def test_every_language_has_englishs_keys_and_placeholders():
    english = _strings("en")
    assert english and all(key.startswith("stax.") for key in english)
    for language in ("es", "fr"):
        own = _strings(language)
        assert sorted(own) == sorted(english), language
        for key, text in english.items():
            assert own[key], (language, key)
            assert set(PLACEHOLDER.findall(own[key])) == set(PLACEHOLDER.findall(text)), key


def test_every_key_in_the_code_has_english_text_and_every_string_is_used():
    english = _strings("en")
    used = {key for source in _code().values() for key in KEY_IN_CODE.findall(source)}
    assert used, "no keys found in app/"
    assert sorted(used - set(english)) == [], "keys missing from en/stax.po"
    assert sorted(set(english) - used) == [], "strings no code uses"


def test_a_keyed_errors_english_text_is_the_catalogs():
    """``Error("text", key=k)``: the English in the code and in en/stax.po agree."""
    english = _strings("en")
    checked = 0
    for path, source in _code().items():
        for node in ast.walk(ast.parse(source)):
            if not isinstance(node, ast.Call):
                continue
            key = next((k.value for k in node.keywords if k.arg == "key"), None)
            if not (isinstance(key, ast.Constant) and isinstance(key.value, str)):
                continue
            # The text is the last plain string passed (envelope() takes the slug first).
            texts = [a.value for a in node.args if isinstance(a, ast.Constant)]
            message = next((t for t in reversed(texts) if isinstance(t, str)), None)
            if message is None or "{" in english[key.value]:
                continue
            # assistant._bad() puts "Task {n}: " in front; its keys all have {n}.
            assert english[key.value] == message, f"{path.name}:{node.lineno}"
            checked += 1
    assert checked > 100


def test_spanish_and_french_are_marked_as_machine_translated():
    add_catalog(LOCALES, domain="stax")
    assert not is_machine_translated("en", domain="stax")
    assert is_machine_translated("es", domain="stax")
    assert is_machine_translated("fr", domain="stax")


def test_placeholders_are_filled_in_each_language():
    add_catalog(LOCALES, domain="stax")
    params = {"title": "Mow lawn"}
    key = "stax.error.payment_job_not_finished"
    assert translate(key, "en", params) == "“Mow lawn” isn't finished yet"
    assert translate(key, "es", params) == "«Mow lawn» todavía no está terminado"
    assert translate(key, "fr", params) == "« Mow lawn » n’est pas encore terminé"


def test_an_error_hint_follows_the_language():
    add_catalog(LOCALES, domain="stax")
    exc = UpstreamError(
        "Claude couldn't respond just now — try again in a moment",
        key="stax.error.assistant_could_not_respond",
        hint="Check the Anthropic key in Settings",
        hint_key="stax.hint.check_ai_key",
    )
    with use_locale("es"):
        r = envelope(exc.status, exc.slug, str(exc), exc.hint, key=exc.key, hint_key=exc.hint_key)
    body = r.body.decode()
    assert "Claude no pudo responder" in body and "Revisa la clave de Anthropic" in body
    assert r.headers["content-language"] == "es"


async def test_errors_follow_accept_language(app, household):
    from .conftest import client

    owner = await household.client_for(await household.person("Owner", "admin"))

    r = await owner.patch(
        "/api/v1/tasks/nope", json={"title": "x"}, headers={"Accept-Language": "es-MX"}
    )
    assert r.status_code == 404 and r.json()["error"] == "not_found"
    assert r.json()["message"] == "No se encontró la tarea"
    assert r.headers["content-language"] == "es-MX"

    r = await owner.post(
        "/api/v1/tasks", json={"title": "x" * 501}, headers={"Accept-Language": "fr"}
    )
    assert r.status_code == 422
    assert r.json()["message"] == "« Title » est trop long (500 caractères max.)"

    r = await owner.patch("/api/v1/tasks/nope", json={"title": "x"})
    assert r.json()["message"] == "Task not found"

    async with client(app) as anonymous:
        r = await anonymous.get("/api/v1/tasks", headers={"Accept-Language": "fr"})
    assert r.status_code == 401 and r.json()["message"] == "Connectez-vous d’abord"
