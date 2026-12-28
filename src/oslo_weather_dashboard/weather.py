"""MET Norway client, forecast calculations and offline demonstration data.

This module intentionally has no Kivy dependency so it can be tested separately.
"""

from __future__ import annotations

import gzip
import json
import logging
import math
import os
import random
import tempfile
import zlib
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

OSLO = ZoneInfo("Europe/Oslo")
API_URL = (
    "https://api.met.no/weatherapi/locationforecast/2.0/compact?lat=59.9139&lon=10.7522"
)
CACHE_PATH = (
    Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    / "oslo-weather-dashboard"
    / "forecast.json"
)
LOG = logging.getLogger(__name__)


def parse_time(value: str) -> datetime:
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Forecast timestamps must include a timezone.")
    return result.astimezone(UTC)


def http_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = parsedate_to_datetime(value)
        return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
    except (TypeError, ValueError, OverflowError):
        return None


def number(value: Any) -> float | None:
    if not isinstance(value, (float, int)) or isinstance(value, bool):
        return None
    result = float(value)
    return result if math.isfinite(result) else None


@dataclass(frozen=True)
class Point:
    time: datetime
    temperature: float | None
    wind: float | None
    wind_direction: float | None
    humidity: float | None
    symbol: str
    precipitation_1h: float | None
    precipitation_6h: float | None

    @property
    def local(self) -> datetime:
        return self.time.astimezone(OSLO)

    @property
    def precipitation(self) -> tuple[float | None, int]:
        if self.precipitation_1h is not None:
            return self.precipitation_1h, 1
        return self.precipitation_6h, 6


@dataclass(frozen=True)
class Day:
    day: date
    points: tuple[Point, ...]
    low: float | None
    high: float | None
    precipitation: float | None
    covered_hours: int
    expected_hours: int
    peak_wind: float | None
    reference: Point | None

    @property
    def details(self) -> tuple[Point, ...]:
        """At most eight points: 3-hour local anchors plus earliest available."""
        if not self.points:
            return ()
        selected = [p for p in self.points if p.local.hour % 3 == 0]
        if not selected:
            selected = list(self.points[::3])
        elif self.points[0] not in selected:
            selected.insert(0, self.points[0])
        return tuple(selected[:8])


def parse_points(payload: dict) -> tuple[Point, ...]:
    """Read documented compact Locationforecast fields; minor omissions allowed."""
    points: dict[datetime, Point] = {}
    for entry in payload["properties"]["timeseries"]:
        try:
            stamp = parse_time(entry["time"])
            data = entry["data"]
            instant = data["instant"]["details"]
            one = data.get("next_1_hours", {})
            six = data.get("next_6_hours", {})
            symbol = (
                one.get("summary", {}).get("symbol_code")
                or six.get("summary", {}).get("symbol_code")
                or data.get("next_12_hours", {}).get("summary", {}).get("symbol_code")
                or "unknown"
            )
            points[stamp] = Point(
                stamp,
                number(instant.get("air_temperature")),
                number(instant.get("wind_speed")),
                number(instant.get("wind_from_direction")),
                number(instant.get("relative_humidity")),
                str(symbol),
                number(one.get("details", {}).get("precipitation_amount")),
                number(six.get("details", {}).get("precipitation_amount")),
            )
        except (KeyError, TypeError, AttributeError, ValueError):
            LOG.warning("Skipping an invalid forecast time step")
    result = tuple(points[k] for k in sorted(points))
    if not result or not any(p.temperature is not None for p in result):
        raise ValueError("No usable temperature forecast in the API response")
    return result


def model_updated(payload: dict) -> datetime | None:
    try:
        return parse_time(payload["properties"]["meta"]["updated_at"])
    except (KeyError, TypeError, AttributeError, ValueError):
        return None


def summarize(payload: dict, now: datetime | None = None) -> tuple[Day, ...]:
    """Three Oslo calendar dates: today (from current hour), tomorrow, next day.

    Precipitation intervals are accumulated without overlap and only when the
    entire interval falls within the displayed local day; coverage is explicit.
    """
    now = (now or datetime.now(UTC)).astimezone(UTC)
    start_hour = now.replace(minute=0, second=0, microsecond=0)
    today = now.astimezone(OSLO).date()
    points = parse_points(payload)
    result = []
    for offset in range(3):
        day = today + timedelta(days=offset)
        midnight = datetime.combine(day, time.min, OSLO).astimezone(UTC)
        end = datetime.combine(day + timedelta(days=1), time.min, OSLO).astimezone(UTC)
        start = max(midnight, start_hour)
        available = tuple(p for p in points if start <= p.time < end)
        temperatures = [p.temperature for p in available if p.temperature is not None]
        winds = [p.wind for p in available if p.wind is not None]
        total = 0.0
        covered = 0
        cursor = start
        for p in available:
            value, duration = p.precipitation
            interval_end = p.time + timedelta(hours=duration)
            if (
                value is not None
                and value >= 0
                and p.time >= cursor
                and interval_end <= end
            ):
                total += value
                covered += duration
                cursor = interval_end
        known_conditions = [p for p in available if p.symbol != "unknown"]
        noon = datetime.combine(day, time(12), OSLO).astimezone(UTC)
        reference = min(
            known_conditions or available,
            key=lambda p: abs(p.time - noon),
            default=None,
        )
        result.append(
            Day(
                day,
                available,
                min(temperatures, default=None),
                max(temperatures, default=None),
                total if covered else None,
                covered,
                max(0, int((end - start).total_seconds() / 3600)),
                max(winds, default=None),
                reference,
            )
        )
    return tuple(result)


def symbol_info(code: str) -> tuple[str, str, bool]:
    """Return (icon family, short condition label, night)."""
    night = code.endswith("_night") or code.endswith("_polartwilight")
    base = code.split("_")[0]
    if "thunder" in base:
        return "thunder", "Thunderstorms", night
    if "sleet" in base:
        return "sleet", "Sleet showers" if "showers" in base else "Sleet", night
    if "snow" in base:
        return (
            "snow",
            "Snow showers"
            if "showers" in base
            else (
                "Heavy snow"
                if "heavy" in base
                else "Light snow"
                if "light" in base
                else "Snow"
            ),
            night,
        )
    if "rain" in base:
        return (
            "rain",
            "Rain showers"
            if "showers" in base
            else (
                "Heavy rain"
                if "heavy" in base
                else "Light rain"
                if "light" in base
                else "Rain"
            ),
            night,
        )
    return {
        "clearsky": ("clear", "Clear sky", night),
        "fair": ("partly", "Fair", night),
        "partlycloudy": ("partly", "Partly cloudy", night),
        "cloudy": ("cloud", "Cloudy", night),
        "fog": ("fog", "Fog", night),
    }.get(base, ("unknown", "Unavailable", night))


def compass(degrees: float | None) -> str:
    if degrees is None:
        return "—"
    return ("N", "NE", "E", "SE", "S", "SW", "W", "NW")[
        int((degrees % 360 + 22.5) // 45) % 8
    ]


@dataclass(frozen=True)
class CacheRecord:
    payload: dict
    checked_at: datetime
    expires_at: datetime
    last_modified: str | None

    def to_json(self) -> dict:
        return {
            "url": API_URL,
            "payload": self.payload,
            "checked_at": self.checked_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
            "last_modified": self.last_modified,
        }

    @classmethod
    def load(cls, path: Path) -> CacheRecord | None:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if raw["url"] != API_URL:
                return None
            parse_points(raw["payload"])
            return cls(
                raw["payload"],
                parse_time(raw["checked_at"]),
                parse_time(raw["expires_at"]),
                raw.get("last_modified"),
            )
        except (OSError, KeyError, AttributeError, ValueError, TypeError):
            return None

    def save(self, path: Path) -> None:
        # Atomic replacement: an interrupted write cannot corrupt the prior cache.
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=path.parent, delete=False
            ) as f:
                temp = Path(f.name)
                json.dump(self.to_json(), f, separators=(",", ":"))
            os.replace(temp, path)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)


@dataclass(frozen=True)
class FetchResult:
    record: CacheRecord | None
    status: str  # live, cached, offline, unavailable
    message: str = ""


class ForecastClient:
    """Single-device client; invoke refresh() from only one worker at a time."""

    def __init__(
        self,
        contact: str,
        refresh_minutes: int = 30,
        cache_path: Path = CACHE_PATH,
        opener=urlopen,
        jitter_seconds: int | None = None,
    ):
        if not contact.strip() or "\n" in contact or "\r" in contact:
            raise ValueError("Set a real contact email or URL in settings.toml.")
        self.user_agent = f"OsloWeatherDashboard/1.0 ({contact.strip()})"
        self.refresh_interval = timedelta(minutes=max(30, refresh_minutes))
        self.jitter = timedelta(
            seconds=random.randint(30, 150)
            if jitter_seconds is None
            else jitter_seconds
        )
        self.cache_path = cache_path
        self.opener = opener
        self.record = CacheRecord.load(cache_path)
        self.retry_at: datetime | None = None
        self.last_error = ""

    def _remember(self, record: CacheRecord) -> None:
        self.record = record
        try:
            record.save(self.cache_path)
        except OSError:
            LOG.warning("Could not write weather cache", exc_info=True)
        self.last_error = ""
        self.retry_at = None

    def _failure(
        self, now: datetime, message: str, retry_after: str | None = None
    ) -> FetchResult:
        delay = timedelta(minutes=15)
        if retry_after:
            try:
                delay = max(delay, timedelta(seconds=max(0, int(retry_after))))
            except (ValueError, OverflowError):
                date_header = http_date(retry_after)
                if date_header:
                    delay = max(delay, date_header - now)
        self.retry_at = now + delay + self.jitter
        self.last_error = message
        LOG.warning("Weather update failed: %s", message)
        return FetchResult(
            self.record, "offline" if self.record else "unavailable", message
        )

    def refresh(self, now: datetime | None = None) -> FetchResult:
        now = (now or datetime.now(UTC)).astimezone(UTC)
        if self.retry_at and now < self.retry_at:
            return FetchResult(
                self.record,
                "offline" if self.record else "unavailable",
                self.last_error,
            )
        if self.record:
            earliest = (
                max(
                    self.record.expires_at,
                    self.record.checked_at + self.refresh_interval,
                )
                + self.jitter
            )
            if now < earliest:
                return FetchResult(self.record, "cached")
        headers = {
            "User-Agent": self.user_agent,
            "Accept": "application/json",
            "Accept-Encoding": "gzip, deflate",
        }
        if self.record and self.record.last_modified:
            headers["If-Modified-Since"] = self.record.last_modified
        request = Request(API_URL, headers=headers)

        def not_modified(response_headers) -> FetchResult:
            if self.record is None:
                return self._failure(now, "Unexpected 304 without cache")
            record = CacheRecord(
                self.record.payload,
                now,
                http_date(response_headers.get("Expires"))
                or now + self.refresh_interval,
                response_headers.get("Last-Modified") or self.record.last_modified,
            )
            self._remember(record)
            return FetchResult(record, "live")

        try:
            with self.opener(request, timeout=15) as response:
                status = response.status
                if status == 304:
                    return not_modified(response.headers)
                if status not in (200, 203):
                    return self._failure(
                        now, f"HTTP {status}", response.headers.get("Retry-After")
                    )
                if status == 203:
                    LOG.warning("MET API returned 203: check API status/deprecation.")
                raw = response.read()
                encoding = response.headers.get("Content-Encoding", "").lower()
                if encoding == "gzip":
                    raw = gzip.decompress(raw)
                elif encoding == "deflate":
                    try:
                        raw = zlib.decompress(raw)
                    except zlib.error:
                        raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                payload = json.loads(raw)
                parse_points(payload)
                record = CacheRecord(
                    payload,
                    now,
                    http_date(response.headers.get("Expires"))
                    or now + self.refresh_interval,
                    response.headers.get("Last-Modified"),
                )
                self._remember(record)
                return FetchResult(record, "live")
        except HTTPError as exc:
            try:
                if exc.code == 304:
                    return not_modified(exc.headers)
                message = f"HTTP {exc.code}"
                if exc.code == 403:
                    message += " · check MET contact / terms"
                elif exc.code == 429:
                    message += " · rate limited"
                return self._failure(now, message, exc.headers.get("Retry-After"))
            finally:
                exc.close()
        except (
            URLError,
            OSError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            EOFError,
            zlib.error,
        ) as exc:
            LOG.debug("Weather request exception", exc_info=True)
            return self._failure(now, f"Network or data error ({type(exc).__name__})")


def demo_payload(now: datetime | None = None) -> dict:
    """Synthetic forecast for UI testing; never returned as real MET data."""
    now = (now or datetime.now(UTC)).astimezone(UTC)
    start = now.replace(minute=0, second=0, microsecond=0)
    dates = now.astimezone(OSLO).date()
    series = []
    for i in range(100):
        stamp = start + timedelta(hours=i)
        local = stamp.astimezone(OSLO)
        offset = (local.date() - dates).days
        temp = [-1, 3, -2, 4, 5, 2][min(max(offset, 0), 5)] + 3.4 * math.cos(
            (local.hour - 14) * math.tau / 24
        )
        night = "_night" if local.hour < 7 or local.hour >= 19 else "_day"
        if offset == 0:
            symbol, precip = "partlycloudy" + night, 0
        elif offset == 1:
            symbol, precip = (
                ("lightrain", 0.4) if 7 <= local.hour < 17 else ("cloudy", 0)
            )
        else:
            symbol, precip = (
                ("snowshowers" + night, 0.3)
                if 5 <= local.hour < 14
                else ("fair" + night, 0)
            )
        series.append(
            {
                "time": stamp.isoformat(),
                "data": {
                    "instant": {
                        "details": {
                            "air_temperature": round(temp, 1),
                            "wind_speed": round(
                                3.0 + 1.5 * math.sin(i / 4) + offset / 2, 1
                            ),
                            "wind_from_direction": (225 + i * 5) % 360,
                            "relative_humidity": 72 + i % 18,
                        }
                    },
                    "next_1_hours": {
                        "summary": {"symbol_code": symbol},
                        "details": {"precipitation_amount": precip},
                    },
                },
            }
        )
    return {
        "properties": {"meta": {"updated_at": now.isoformat()}, "timeseries": series}
    }
