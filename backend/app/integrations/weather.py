"""Weather provider (Open-Meteo, no API key) with caching and graceful failure.

Weather is an optional signal: when it is unavailable the recommender simply ignores it (or uses a
temperature the user supplied explicitly) and reports that weather was not considered.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class WeatherSnapshot:
    temperature_c: float
    apparent_temperature_c: float
    precipitation_mm: float
    source: str  # "open-meteo" | "user"


@dataclass(frozen=True)
class GeoLocation:
    name: str
    latitude: float
    longitude: float


class OpenMeteoWeather:
    FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
    GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
    TTL_SECONDS = 1800

    def __init__(self) -> None:
        self._cache: dict[tuple[float, float], tuple[float, WeatherSnapshot]] = {}
        self._lock = threading.Lock()

    def current(self, latitude: float, longitude: float) -> WeatherSnapshot | None:
        settings = get_settings()
        if not settings.weather_enabled:
            return None
        key = (round(latitude, 1), round(longitude, 1))  # ~10 km grid: cache shared by nearby users
        with self._lock:
            cached = self._cache.get(key)
            if cached and cached[0] > time.time():
                return cached[1]
        try:
            response = httpx.get(self.FORECAST_URL, timeout=settings.weather_timeout_seconds, params={
                "latitude": key[0], "longitude": key[1],
                "current": "temperature_2m,apparent_temperature,precipitation",
            })
            response.raise_for_status()
            current = response.json()["current"]
            snapshot = WeatherSnapshot(float(current["temperature_2m"]), float(current["apparent_temperature"]),
                                       float(current.get("precipitation", 0.0)), "open-meteo")
        except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
            logger.warning("Weather lookup failed: %s", exc)
            return None
        with self._lock:
            self._cache[key] = (time.time() + self.TTL_SECONDS, snapshot)
        return snapshot

    def geocode(self, city: str) -> GeoLocation | None:
        try:
            response = httpx.get(self.GEOCODE_URL, params={"name": city, "count": 1, "country": "IN"},
                                 timeout=get_settings().weather_timeout_seconds)
            response.raise_for_status()
            results = response.json().get("results") or []
            if not results:
                return None
            top = results[0]
            return GeoLocation(top["name"], float(top["latitude"]), float(top["longitude"]))
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            logger.warning("Geocoding failed for %r: %s", city, exc)
            return None


_weather = OpenMeteoWeather()


def get_weather_provider() -> OpenMeteoWeather:
    return _weather
