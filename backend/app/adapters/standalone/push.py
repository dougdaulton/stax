"""Web Push (RFC 8030/8291/8292): pywebpush encrypts and py_vapid signs; httpx sends.

Sending through the app's shared ``httpx`` client (not pywebpush's own
requests/aiohttp call) keeps one connection pool, one timeout and one proxy
setup for every outbound call, and lets tests swap the transport.
"""

from __future__ import annotations

import json
import logging
from typing import Any
from urllib.parse import urlsplit

import httpx
from py_vapid import Vapid
from pywebpush import WebPusher

from ...domain.clock import Clock
from ...domain.notify import PushOutcome, PushSubscription

log = logging.getLogger("stax.push")

# What the old Node web-push library sent by default: keep a message queued at
# the push service for four weeks while the device is offline.
DEFAULT_TTL = 4 * 7 * 24 * 3600
# A VAPID token may live at most 24 hours; 12 is the common choice.
TOKEN_SECONDS = 12 * 3600


def vapid_subject(value: str) -> str:
    """Push services want a ``mailto:`` or ``https:`` contact; accept a bare address."""
    v = value.strip()
    if v.startswith(("mailto:", "https:", "http:")):
        return v
    return f"mailto:{v}" if "@" in v else v


class WebPushSender:
    def __init__(
        self,
        http: httpx.AsyncClient,
        *,
        private_key: str,
        subject: str,
        clock: Clock,
        ttl: int = DEFAULT_TTL,
    ) -> None:
        self.http = http
        self.vapid = Vapid.from_string(private_key)
        self.subject = vapid_subject(subject)
        self.clock = clock
        self.ttl = ttl

    def _request(self, sub: PushSubscription, data: bytes) -> tuple[dict[str, str], bytes]:
        pusher = WebPusher(
            {"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}}
        )
        body = pusher.encode(data, "aes128gcm")["body"]
        parts = urlsplit(sub.endpoint)
        claims = {
            "sub": self.subject,
            "aud": f"{parts.scheme}://{parts.netloc}",
            "exp": int(self.clock.now().timestamp()) + TOKEN_SECONDS,
        }
        headers = {
            "Content-Encoding": "aes128gcm",
            "Content-Type": "application/octet-stream",
            "TTL": str(self.ttl),
            **self.vapid.sign(claims),
        }
        return headers, body

    async def send(self, sub: PushSubscription, payload: dict[str, Any]) -> PushOutcome:
        try:
            headers, body = self._request(sub, json.dumps(payload).encode())
            res = await self.http.post(sub.endpoint, content=body, headers=headers)
        except Exception as exc:  # noqa: BLE001 - one bad browser never stops the rest
            log.warning("push send failed: %s", type(exc).__name__)
            return "failed"
        if res.status_code in (404, 410):
            return "gone"
        if res.status_code >= 400:
            log.warning("push service answered HTTP %s", res.status_code)
            return "failed"
        return "sent"
