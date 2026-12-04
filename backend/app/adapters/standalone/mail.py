"""Email: Resend when RESEND_API_KEY is set, otherwise printed to the log (development)."""

from __future__ import annotations

import logging

import httpx

log = logging.getLogger("stax.mail")


class ResendMailer:
    URL = "https://api.resend.com/emails"

    def __init__(self, client: httpx.AsyncClient, api_key: str, sender: str) -> None:
        self.client = client
        self.api_key = api_key
        self.sender = sender

    async def send(self, *, to: str, subject: str, html: str) -> None:
        res = await self.client.post(
            self.URL,
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"from": self.sender, "to": [to], "subject": subject, "html": html},
        )
        if res.status_code >= 400:
            raise RuntimeError(f"Resend HTTP {res.status_code}")


class LogMailer:
    """Dev fallback when no mail key is set: logs the message instead of sending it."""

    def __init__(self) -> None:
        self.sent: list[dict[str, str]] = []

    async def send(self, *, to: str, subject: str, html: str) -> None:
        self.sent.append({"to": to, "subject": subject, "html": html})
        log.info("[mail:dev] to=%s subject=%r\n%s", to, subject, html)
