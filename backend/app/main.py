"""Entrypoint, where `sane init` puts it.

Run with ``uvicorn app.main:create_app --factory``.
"""

from app.api.app import create_app

__all__ = ["create_app"]
