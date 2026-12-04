"""The migrations and the models describe the same schema (`alembic check`)."""

from __future__ import annotations

from alembic.config import Config

from alembic import command

from .conftest import BACKEND


def test_models_match_migrations(database_url):
    # database_url is already migrated to head, on SQLite and (if set) Postgres.
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["url"] = database_url
    cfg.attributes["configure_logger"] = False
    command.check(cfg)  # raises if a model change has no migration
