"""iMessage/SMS through a BlueBubbles server (https://bluebubbles.app).

BlueBubbles is a small app on a Mac signed in to iMessage that exposes a REST
API, so Stax can text people without a paid SMS gateway. Settings:
``BLUEBUBBLES_URL`` (e.g. a Tailscale address), ``BLUEBUBBLES_PASSWORD``, and
optionally ``BLUEBUBBLES_GROUP_GUID`` for a household group chat.

Every call is best effort: it returns False instead of raising, and never
logs the password (it travels as a query parameter, so neither the URL nor an
httpx error message is logged).
"""

from __future__ import annotations

import logging
import re
import uuid

import httpx

log = logging.getLogger("stax.bluebubbles")

TIMEOUT_SECONDS = 5.0


def normalize_phone(phone: str) -> str | None:
    """E.164 for US numbers typed loosely; anything already starting with + as is."""
    digits = re.sub(r"[^\d+]", "", phone)
    if digits.startswith("+"):
        return digits
    if len(digits) == 10:
        return f"+1{digits}"
    if len(digits) == 11 and digits.startswith("1"):
        return f"+{digits}"
    return None


class BlueBubblesSender:
    def __init__(
        self, http: httpx.AsyncClient, *, url: str, password: str, group_guid: str | None = None
    ) -> None:
        self.http = http
        self.base = url.rstrip("/")
        self.password = password
        self.group_guid = group_guid

    async def _post(self, chat_guid: str, text: str) -> bool:
        try:
            res = await self.http.post(
                f"{self.base}/api/v1/message/text",
                params={"password": self.password},
                json={
                    "chatGuid": chat_guid,
                    "tempGuid": str(uuid.uuid4()),
                    "message": text,
                    "method": "apple-script",
                },
                timeout=TIMEOUT_SECONDS,
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("bluebubbles request failed: %s", type(exc).__name__)
            return False
        if res.status_code >= 400:
            log.warning("bluebubbles answered HTTP %s", res.status_code)
            return False
        return True

    async def send_text(self, phone: str, text: str) -> bool:
        number = normalize_phone(phone)
        if number is None:
            return False
        return await self._post(f"any;-;{number}", text)

    async def send_group(self, text: str) -> bool:
        """Post to the household group chat, when one is configured."""
        if not self.group_guid:
            return False
        return await self._post(self.group_guid, text)
