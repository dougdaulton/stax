"""The ``settings`` table (instance-wide key/value text) as the core's ``SettingsStore``."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from .tables import SettingRow


class SqlSettingsStore:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def get(self, key: str) -> str | None:
        row = await self.s.get(SettingRow, key)
        return row.value if row else None

    async def put(self, key: str, value: str, at: datetime) -> None:
        row = await self.s.get(SettingRow, key)
        if row is None:
            self.s.add(SettingRow(key=key, value=value, updated_at=at))
        else:
            row.value = value
            row.updated_at = at
        await self.s.flush()

    async def delete(self, key: str) -> None:
        row = await self.s.get(SettingRow, key)
        if row is not None:
            await self.s.delete(row)
            await self.s.flush()
