"""Keyless current-weather lookup using the public Open-Meteo Forecast API."""

from __future__ import annotations

import math
from typing import Any

import httpx


OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
CURRENT_VARIABLES = (
    "temperature_2m,relative_humidity_2m,apparent_temperature,"
    "precipitation,weather_code,wind_speed_10m,wind_direction_10m"
)


def get_weather(
    latitude: float,
    longitude: float,
    *,
    timezone_name: str = "auto",
    client: httpx.Client | None = None,
    timeout_seconds: float = 15.0,
) -> dict[str, Any]:
    """Fetch current conditions for validated WGS84 coordinates."""

    latitude = float(latitude)
    longitude = float(longitude)
    if not math.isfinite(latitude) or not -90 <= latitude <= 90:
        raise ValueError("latitude must be between -90 and 90")
    if not math.isfinite(longitude) or not -180 <= longitude <= 180:
        raise ValueError("longitude must be between -180 and 180")
    if not timezone_name or len(timezone_name) > 64:
        raise ValueError("timezone_name must be a valid timezone identifier or 'auto'")

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": CURRENT_VARIABLES,
        "timezone": timezone_name,
    }
    owns_client = client is None
    session = client or httpx.Client(timeout=timeout_seconds)
    try:
        response = session.get(OPEN_METEO_URL, params=params)
        response.raise_for_status()
        payload = response.json()
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Open-Meteo request failed: {type(exc).__name__}") from exc
    finally:
        if owns_client:
            session.close()

    current = payload.get("current")
    if not isinstance(current, dict):
        raise RuntimeError("Open-Meteo response did not include current conditions")
    return {
        "latitude": payload.get("latitude", latitude),
        "longitude": payload.get("longitude", longitude),
        "timezone": payload.get("timezone", timezone_name),
        "current": current,
        "units": payload.get("current_units", {}),
        "source": "Open-Meteo",
        "attribution": "Weather data by Open-Meteo (CC BY 4.0)",
    }
