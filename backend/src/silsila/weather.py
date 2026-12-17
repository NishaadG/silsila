"""Tonight's lowest temperature, from Open-Meteo."""

from __future__ import annotations

from datetime import datetime, timedelta

import httpx

COLD = 10.0  # Celsius. The weather office calls a minimum of 10 or less cold in the plains.


def lowest_tonight(lat: float, lon: float, now: datetime) -> float:
    answer = httpx.get(
        "https://api.open-meteo.com/v1/forecast",
        params={"latitude": lat, "longitude": lon, "hourly": "temperature_2m", "timezone": "Asia/Kolkata", "forecast_days": 2},
        timeout=15,
    )
    answer.raise_for_status()
    hourly = answer.json()["hourly"]
    return lowest(hourly["time"], hourly["temperature_2m"], now)


def lowest(times: list[str], degrees: list[float], now: datetime) -> float:
    until = now + timedelta(hours=14)
    return min(d for t, d in zip(times, degrees, strict=True) if now <= datetime.fromisoformat(t) <= until)
