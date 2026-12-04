"""Work-day weather from Open-Meteo (free, no key), for the household's STAX_LAT/STAX_LON.

Best effort: any failure (network, odd payload) is "no weather", and the
screens leave the chip out. Results are cached in memory per place and date
for an hour, as before, so a busy work-days page doesn't refetch every view.
"""

from __future__ import annotations

import logging
import time as _time
from datetime import date

import httpx

from ...domain.workdays import DayWeather, c_to_f, summarize_weather

log = logging.getLogger("stax.weather")

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
TTL_SECONDS = 60 * 60

_cache: dict[tuple[float, float, date], tuple[float, DayWeather]] = {}


class OpenMeteoWeather:
    def __init__(self, http: httpx.AsyncClient, lat: float, lon: float) -> None:
        self.http = http
        self.lat = lat
        self.lon = lon

    async def forecast(self, day: date) -> DayWeather | None:
        key = (self.lat, self.lon, day)
        hit = _cache.get(key)
        if hit and _time.monotonic() - hit[0] < TTL_SECONDS:
            return hit[1]
        try:
            res = await self.http.get(
                FORECAST_URL,
                params={
                    "latitude": self.lat,
                    "longitude": self.lon,
                    "daily": "temperature_2m_max,temperature_2m_min,"
                    "precipitation_probability_max,weathercode",
                    "timezone": "auto",
                    "start_date": day.isoformat(),
                    "end_date": day.isoformat(),
                },
                timeout=5.0,
            )
            if res.status_code != 200:
                return None
            daily = (res.json() or {}).get("daily") or {}
        except (httpx.HTTPError, ValueError):
            log.info("weather lookup failed", exc_info=True)
            return None

        def first(name: str) -> object:
            values = daily.get(name)
            return values[0] if isinstance(values, list) and values else None

        max_c, min_c, code = (
            first("temperature_2m_max"),
            first("temperature_2m_min"),
            first("weathercode"),
        )
        if not _number(max_c) or not _number(min_c):
            return None
        precip = first("precipitation_probability_max")
        data = DayWeather(
            max_c=max_c,  # type: ignore[arg-type]
            min_c=min_c,  # type: ignore[arg-type]
            max_f=c_to_f(max_c),  # type: ignore[arg-type]
            min_f=c_to_f(min_c),  # type: ignore[arg-type]
            precip_probability=precip if _number(precip) else 0,  # type: ignore[arg-type]
            summary=summarize_weather(int(code) if _number(code) else -1),  # type: ignore[arg-type]
        )
        _cache[key] = (_time.monotonic(), data)
        return data


def _number(v: object) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool)


def clear_cache() -> None:
    """Tests only."""
    _cache.clear()
