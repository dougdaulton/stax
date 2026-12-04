"""The notifier's channel choice (fakes at the push/iMessage/mail ports, real database),
and the Web Push and BlueBubbles adapters against a mocked HTTP transport."""

from __future__ import annotations

import base64
import json
import os
import uuid
from urllib.parse import parse_qs, urlsplit

import http_ece
import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import select

from app.adapters.sql.common import ensure_master_list
from app.adapters.sql.notify import SqlNotifyRepository
from app.adapters.sql.tables import PushSubRow, TaskRow, UserRow
from app.adapters.standalone.bluebubbles import BlueBubblesSender, normalize_phone
from app.adapters.standalone.mail import LogMailer
from app.adapters.standalone.notify import make_notifier
from app.adapters.standalone.push import DEFAULT_TTL, WebPushSender, vapid_subject
from app.api.container import Container
from app.domain.clock import FixedClock
from app.domain.notify import FanOutNotifier, PushSubscription

from .conftest import PERSONA, TENANT, make_settings, tx

pytestmark = pytest.mark.anyio


class FakePush:
    """Answers per endpoint: ``sent`` unless told ``gone``/``failed``/``raise``."""

    def __init__(self, answers: dict[str, str] | None = None) -> None:
        self.answers = answers or {}
        self.sent: list[tuple[str, dict]] = []

    async def send(self, sub: PushSubscription, payload: dict):
        answer = self.answers.get(sub.endpoint, "sent")
        if answer == "raise":
            raise RuntimeError("push service exploded")
        self.sent.append((sub.endpoint, payload))
        return answer


class FakeText:
    def __init__(self, ok: bool = True) -> None:
        self.ok = ok
        self.sent: list[tuple[str, str]] = []

    async def send_text(self, phone: str, text: str) -> bool:
        self.sent.append((phone, text))
        return self.ok


class BrokenMailer:
    async def send(self, *, to: str, subject: str, html: str) -> None:
        raise RuntimeError("mail down")


async def _person(app, pref: str, *, phone: str | None = "5551234567", email=True, subs=()) -> str:
    async with tx(app) as s:
        row = UserRow(
            name="Pat",
            email=f"pat{uuid.uuid4().hex[:6]}@example.com" if email else None,
            phone=phone,
            notify_pref=pref,
            role="member",
        )
        s.add(row)
        await s.flush()
        for endpoint in subs:
            s.add(PushSubRow(user_id=row.id, endpoint=endpoint, keys_p256dh="p", keys_auth="a"))
        return row.id


def _scope(user_id: str):
    from app.domain.models import Scope

    return Scope(user_id=user_id, tenant_id=TENANT, persona_id=PERSONA)


async def _notify(app, user_id: str, *, push=None, text=None, mailer=None, **kw) -> None:
    async with tx(app) as s:
        notifier = FanOutNotifier(
            SqlNotifyRepository(s),
            push=push,
            text=text,
            mailer=mailer,
            public_url="https://stax.test/",
        )
        await notifier.notify(
            _scope(user_id),
            user_id,
            title=kw.pop("title", "New job"),
            body=kw.pop("body", "Mow the lawn"),
            **kw,
        )


@pytest.mark.parametrize(
    ("pref", "subs", "text_ok", "expect_text", "expect_email"),
    [
        # Email preference: push and email both, never a text.
        ("email", ["https://p/1"], True, False, True),
        # Texts preferred and push reached a browser: push + text, no email.
        ("sms", ["https://p/1"], True, True, False),
        # Texts preferred, no browser subscribed: the text alone is enough.
        ("sms", [], True, True, False),
        # Texts preferred but BlueBubbles refused and no push: email is the fallback.
        ("sms", [], False, True, True),
        # Both: every channel.
        ("both", ["https://p/1"], True, True, True),
        # Email preference with nothing else: email.
        ("email", [], True, False, True),
    ],
)
async def test_channel_choice(app, pref, subs, text_ok, expect_text, expect_email):
    uid = await _person(app, pref, subs=subs)
    push, text, mail = FakePush(), FakeText(ok=text_ok), LogMailer()
    await _notify(app, uid, push=push, text=text, mailer=mail, url="/jobs/1")
    assert [e for e, _ in push.sent] == subs
    assert bool(text.sent) is expect_text
    assert bool(mail.sent) is expect_email
    if expect_text:
        assert text.sent == [("5551234567", "New job\nMow the lawn\nhttps://stax.test/jobs/1")]
    if expect_email:
        (m,) = mail.sent
        assert m["to"].startswith("pat") and m["subject"] == "New job"
        assert "Mow the lawn" in m["html"] and 'href="https://stax.test/jobs/1"' in m["html"]


async def test_sms_without_a_phone_or_a_server_falls_back_to_email(app):
    no_phone = await _person(app, "sms", phone=None)
    mail, text = LogMailer(), FakeText()
    await _notify(app, no_phone, push=FakePush(), text=text, mailer=mail)
    assert text.sent == [] and len(mail.sent) == 1

    phone = await _person(app, "sms")
    mail = LogMailer()
    await _notify(app, phone, push=None, text=None, mailer=mail)
    assert len(mail.sent) == 1
    assert 'href="https://stax.test/dashboard"' in mail.sent[0]["html"]


async def test_custom_email_html_and_escaping(app):
    uid = await _person(app, "email")
    mail = LogMailer()
    await _notify(app, uid, mailer=mail, email_html="<p>custom</p>")
    assert mail.sent[0]["html"] == "<p>custom</p>"
    mail = LogMailer()
    await _notify(app, uid, mailer=mail, body="Fix <script>x</script> & go")
    assert "<script>" not in mail.sent[0]["html"]
    assert "Fix &lt;script&gt;x&lt;/script&gt; &amp; go" in mail.sent[0]["html"]


async def test_nobody_to_email_and_unknown_people_are_quiet(app):
    uid = await _person(app, "email", email=False)
    mail = LogMailer()
    await _notify(app, uid, push=FakePush(), mailer=mail)
    await _notify(app, "nobody", push=FakePush(), mailer=mail)
    assert mail.sent == []


async def test_push_carries_the_badge_and_prunes_dead_subscriptions(app):
    uid = await _person(app, "sms", subs=["https://p/live", "https://p/gone", "https://p/flaky"])
    async with tx(app) as s:
        admin = UserRow(name="Ada", email="ada@example.com", role="admin")
        s.add(admin)
        await s.flush()
        lst = await ensure_master_list(s, _scope(admin.id), admin.id)
        src = TaskRow(
            list_id=lst, title="m", created_by=admin.id, tenant_id=TENANT, persona_id=PERSONA
        )
        s.add(src)
        await s.flush()
        for _ in range(2):
            s.add(
                TaskRow(
                    list_id=lst,
                    title="copy",
                    created_by=admin.id,
                    status="assigned",
                    assigned_to_user_id=uid,
                    source_task_id=src.id,
                    tenant_id=TENANT,
                    persona_id=PERSONA,
                )
            )
    push = FakePush({"https://p/gone": "gone", "https://p/flaky": "failed"})
    mail, text = LogMailer(), FakeText()
    await _notify(app, uid, push=push, text=text, mailer=mail, url="/jobs")
    assert push.sent[0][1] == {
        "title": "New job",
        "body": "Mow the lawn",
        "badge": 2,
        "url": "/jobs",
    }
    async with tx(app) as s:
        left = {r.endpoint for r in (await s.execute(select(PushSubRow))).scalars()}
    # 404/410 removes the row; any other failure keeps it for next time.
    assert left == {"https://p/live", "https://p/flaky"}

    # No url: the payload leaves it out (the service worker opens the app's start).
    push = FakePush()
    await _notify(app, uid, push=push, text=text, mailer=mail)
    assert "url" not in push.sent[0][1]


async def test_never_raises(app):
    uid = await _person(app, "both", subs=["https://p/boom"])
    text = FakeText()
    # Push blows up, mail is down: the caller still gets no exception, and the
    # text still goes out.
    await _notify(
        app,
        uid,
        push=FakePush({"https://p/boom": "raise"}),
        text=text,
        mailer=BrokenMailer(),
    )
    assert len(text.sent) == 1

    class BrokenRepo:
        async def recipient(self, user_id):
            raise RuntimeError("db gone")

    await FanOutNotifier(BrokenRepo(), push=None, text=None, mailer=None, public_url="").notify(
        _scope(uid), uid, title="t", body="b"
    )


async def test_push_failure_falls_back_to_email_for_sms_people(app):
    uid = await _person(app, "sms", phone=None, subs=["https://p/boom"])
    mail = LogMailer()
    await _notify(app, uid, push=FakePush({"https://p/boom": "raise"}), mailer=mail)
    assert len(mail.sent) == 1


async def test_make_notifier_wires_configured_channels(database_url):
    settings = make_settings(
        database_url,
        vapid_public_key="pub",
        vapid_private_key=_b64(_raw_private(ec.generate_private_key(ec.SECP256R1()))),
        vapid_subject="admin@example.com",
        bluebubbles_url="http://bb.local:1234/",
        bluebubbles_password="secret",
    )
    container = Container.build(settings, clock=FixedClock(), mailer=LogMailer())
    async with container.db.sessionmaker() as s:
        n = make_notifier(container, s)
        assert isinstance(n, FanOutNotifier)
        assert isinstance(n.push, WebPushSender) and n.push.subject == "mailto:admin@example.com"
        assert isinstance(n.text, BlueBubblesSender) and n.text.base == "http://bb.local:1234"
        assert n.mailer is container.mailer and n.public_url == "http://testserver"
    await container.close()

    bare = Container.build(make_settings(database_url), clock=FixedClock(), mailer=LogMailer())
    async with bare.db.sessionmaker() as s:
        n = make_notifier(bare, s)
        assert n.push is None and n.text is None
    await bare.close()


# ---------------------------------------------------------------- Web Push adapter


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _raw_private(key: ec.EllipticCurvePrivateKey) -> bytes:
    return key.private_numbers().private_value.to_bytes(32, "big")


def _browser():
    """A browser's subscription keys, as PushManager.subscribe() makes them."""
    receiver = ec.generate_private_key(ec.SECP256R1())
    p256dh = receiver.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    auth = os.urandom(16)
    return receiver, _b64(p256dh), auth


async def test_web_push_sender_encrypts_signs_and_reports():
    vapid = ec.generate_private_key(ec.SECP256R1())
    receiver, p256dh, auth = _browser()
    seen: list[httpx.Request] = []
    status = {"code": 201}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status["code"])

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    sender = WebPushSender(
        http,
        private_key=_b64(_raw_private(vapid)),
        subject="mailto:admin@example.com",
        clock=FixedClock(),
    )
    sub = PushSubscription(
        id="s1", endpoint="https://push.example.com/v1/abc", p256dh=p256dh, auth=_b64(auth)
    )
    payload = {"title": "Hi", "body": "There", "badge": 3}

    assert await sender.send(sub, payload) == "sent"
    req = seen[0]
    assert str(req.url) == sub.endpoint
    assert req.headers["content-encoding"] == "aes128gcm"
    assert req.headers["ttl"] == str(DEFAULT_TTL)
    assert req.headers["authorization"].startswith("vapid t=")
    # The browser can decrypt it back to the JSON payload.
    plain = http_ece.decrypt(
        req.content, private_key=receiver, auth_secret=auth, version="aes128gcm"
    )
    assert json.loads(plain) == payload
    # The VAPID token is for this push service's origin and expires 12h after "now".
    token = req.headers["authorization"].split("t=", 1)[1].split(",", 1)[0]
    claims = json.loads(base64.urlsafe_b64decode(token.split(".")[1] + "=="))
    assert claims["aud"] == "https://push.example.com"
    assert claims["sub"] == "mailto:admin@example.com"
    assert claims["exp"] == int(FixedClock().now().timestamp()) + 12 * 3600

    for code, outcome in ((410, "gone"), (404, "gone"), (500, "failed"), (429, "failed")):
        status["code"] = code
        assert await sender.send(sub, payload) == outcome

    def explode(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route")

    sender.http = httpx.AsyncClient(transport=httpx.MockTransport(explode))
    assert await sender.send(sub, payload) == "failed"
    bad = PushSubscription(id="s2", endpoint=sub.endpoint, p256dh="", auth="")
    assert await sender.send(bad, payload) == "failed"
    await http.aclose()
    await sender.http.aclose()


def test_vapid_subject():
    assert vapid_subject("admin@example.com") == "mailto:admin@example.com"
    assert vapid_subject(" mailto:a@b.co ") == "mailto:a@b.co"
    assert vapid_subject("https://stax.team") == "https://stax.team"


# ---------------------------------------------------------------- BlueBubbles adapter


def test_normalize_phone():
    assert normalize_phone("(555) 123-4567") == "+15551234567"
    assert normalize_phone("1 555 123 4567") == "+15551234567"
    assert normalize_phone("+44 20 7946 0958") == "+442079460958"
    assert normalize_phone("12345") is None


async def test_bluebubbles_sender():
    seen: list[httpx.Request] = []
    status = {"code": 200}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status["code"], json={})

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    bb = BlueBubblesSender(http, url="http://bb.local:1234/", password="p&w", group_guid="g-1")

    assert await bb.send_text("(555) 123-4567", "hello") is True
    req = seen[-1]
    parts = urlsplit(str(req.url))
    assert parts.path == "/api/v1/message/text"
    assert parse_qs(parts.query) == {"password": ["p&w"]}
    body = json.loads(req.content)
    assert body["chatGuid"] == "any;-;+15551234567" and body["message"] == "hello"
    assert body["method"] == "apple-script" and body["tempGuid"]

    assert await bb.send_text("123", "nope") is False
    assert len(seen) == 1  # an unusable number never reaches the server

    assert await bb.send_group("all hands") is True
    assert json.loads(seen[-1].content)["chatGuid"] == "g-1"

    status["code"] = 500
    assert await bb.send_text("5551234567", "x") is False

    def explode(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("slow")

    bb.http = httpx.AsyncClient(transport=httpx.MockTransport(explode))
    assert await bb.send_text("5551234567", "x") is False
    no_group = BlueBubblesSender(http, url="http://bb", password="p")
    assert await no_group.send_group("x") is False
    await http.aclose()
    await bb.http.aclose()
