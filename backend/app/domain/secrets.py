"""Secrets at rest (the in-app Anthropic key): AES-256-GCM, byte-compatible with the old app.

The Next.js app stored ciphertext as ``"<iv b64>:<authTag b64>:<ciphertext b64>"``
(12-byte IV, 16-byte tag, standard base64) under a key taken from
``ENCRYPTION_KEY`` (64 hex chars used raw, anything else SHA-256'd) or, failing
that, ``SHA-256("stax:secret-encryption:v1:" + AUTH_SECRET)``. Keeping the exact
format and derivation means a key an admin saved before the move still
decrypts. The key only ever comes from the environment, so a database dump
alone can't decrypt what is stored.

Pure computation (no I/O), so it lives in the core and the assistant can reuse it.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import os
import re

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_HEX_KEY = re.compile(r"^[0-9a-fA-F]{64}$")
_AUTH_SECRET_DOMAIN = "stax:secret-encryption:v1:"
_IV_BYTES = 12
_TAG_BYTES = 16


class SecretError(Exception):
    """The payload is malformed or doesn't decrypt under this key (wrong key, tampered)."""


def derive_key(encryption_key: str | None, auth_secret: str | None) -> bytes | None:
    """The 32-byte AES key, from the same sources and in the same order as lib/crypto.ts."""
    if encryption_key:
        if _HEX_KEY.match(encryption_key):
            return bytes.fromhex(encryption_key)
        return hashlib.sha256(encryption_key.encode()).digest()
    if auth_secret:
        return hashlib.sha256(f"{_AUTH_SECRET_DOMAIN}{auth_secret}".encode()).digest()
    return None


class SecretBox:
    """Encrypts and decrypts short secrets with one AES-256-GCM key."""

    def __init__(self, key: bytes) -> None:
        if len(key) != 32:
            raise ValueError("AES-256 needs a 32-byte key")
        self._aead = AESGCM(key)

    @classmethod
    def from_env(cls, encryption_key: str | None, auth_secret: str | None) -> SecretBox | None:
        """None when neither ENCRYPTION_KEY nor AUTH_SECRET is set (nothing can be stored)."""
        key = derive_key(encryption_key, auth_secret)
        return cls(key) if key else None

    def encrypt(self, plain: str) -> str:
        iv = os.urandom(_IV_BYTES)
        sealed = self._aead.encrypt(iv, plain.encode("utf-8"), None)
        data, tag = sealed[:-_TAG_BYTES], sealed[-_TAG_BYTES:]
        return ":".join(base64.b64encode(part).decode("ascii") for part in (iv, tag, data))

    def decrypt(self, payload: str) -> str:
        # Like the TS: the first three parts are used; any missing one is malformed.
        parts = payload.split(":")
        if len(parts) < 3 or not all(parts[:3]):
            raise SecretError("Malformed ciphertext")
        try:
            iv, tag, data = (base64.b64decode(p) for p in parts[:3])
        except (binascii.Error, ValueError) as exc:
            raise SecretError("Malformed ciphertext") from exc
        if len(tag) != _TAG_BYTES or not iv:
            raise SecretError("Malformed ciphertext")
        try:
            return self._aead.decrypt(iv, data + tag, None).decode("utf-8")
        except (InvalidTag, UnicodeDecodeError) as exc:
            raise SecretError("Could not decrypt the stored secret") from exc
