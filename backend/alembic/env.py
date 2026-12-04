"""Alembic environment: Stax's own track, in the ``stax`` schema.

Sane's tables are migrated by Sane's own track, which runs first:
``python -m sane_core.cli db upgrade`` (run from this folder) brings Sane's
track to head and then this one. ``run_track`` keeps this track's version
table in ``stax`` and compares only ``stax`` tables, so Sane's are never
touched. The URL is DATABASE_URL, as the app reads it.
"""

from __future__ import annotations

from logging.config import fileConfig

from sane_core.migrations import run_track

from alembic import context
from app.adapters.sql import tables  # noqa: F401 - registers the tables
from app.adapters.sql.base import SCHEMA, Base
from app.config import Settings

config = context.config
if config.config_file_name and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name)


run_track(
    schema=SCHEMA,
    target_metadata=Base.metadata,
    url=config.attributes.get("url") or Settings().database_url,
)
