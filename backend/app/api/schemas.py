"""Base for request/response bodies: camelCase on the wire, as the screens' TypeScript types.

Times are ISO 8601 with an offset (``+00:00``), dates ``YYYY-MM-DD``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, PlainSerializer
from pydantic.alias_generators import to_camel


def _iso(dt: datetime) -> str:
    # SQLite returns naive datetimes; they are UTC.
    return (dt if dt.tzinfo else dt.replace(tzinfo=UTC)).isoformat()


# Use for every datetime field in a response.
Timestamp = Annotated[datetime, PlainSerializer(_iso, return_type=str)]


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)


class Ok(ApiModel):
    ok: bool = True


def camel(d: dict[str, Any]) -> dict[str, Any]:
    return {to_camel(k): v for k, v in d.items()}
