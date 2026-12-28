"""Unit tests run without Kivy, network access or a Raspberry Pi."""

import gzip
import json
import tempfile
import unittest
from datetime import UTC, date, datetime, timedelta
from email.utils import format_datetime
from pathlib import Path
from urllib.error import HTTPError, URLError

from oslo_weather_dashboard.weather import (
    API_URL,
    CacheRecord,
    ForecastClient,
    compass,
    demo_payload,
    model_updated,
    parse_points,
    summarize,
    symbol_info,
)

NOW = datetime(2026, 12, 28, 8, 30, tzinfo=UTC)


def payload_for(entries):
    return {
        "properties": {"meta": {"updated_at": NOW.isoformat()}, "timeseries": entries}
    }


def entry(stamp, temp=0, one=None, six=None, symbol="cloudy"):
    data = {
        "instant": {
            "details": {
                "air_temperature": temp,
                "wind_speed": 4.2,
                "wind_from_direction": 225,
                "relative_humidity": 80,
            }
        }
    }
    for n, val in [(1, one), (6, six)]:
        if val is not None:
            data[f"next_{n}_hours"] = {
                "summary": {"symbol_code": symbol},
                "details": {"precipitation_amount": val},
            }
    return {"time": stamp.isoformat(), "data": data}


class FakeResponse:
    def __init__(self, body, headers=None, status=200):
        self.body = body
        self.headers = headers or {}
        self.status = status

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class ForecastTests(unittest.TestCase):
    def test_three_local_calendar_days(self):
        now = datetime(2026, 12, 28, 23, 30, tzinfo=UTC)
        days = summarize(demo_payload(now), now)
        self.assertEqual(
            [d.day for d in days],
            [date(2026, 12, 29), date(2026, 12, 30), date(2026, 12, 31)],
        )
        self.assertEqual(days[0].points[0].local.hour, 0)
        self.assertEqual(days[0].expected_hours, 24)
        self.assertEqual(len(days[1].details), 8)

    def test_today_does_not_show_elapsed_hours(self):
        data = demo_payload(NOW - timedelta(hours=9))
        day = summarize(data, NOW)[0]
        self.assertTrue(all(p.time >= NOW.replace(minute=0) for p in day.points))
        self.assertEqual(day.points[0].local.hour, 9)
        self.assertEqual(day.expected_hours, 15)
        self.assertEqual(day.covered_hours, 15)
        self.assertEqual(day.high, max(p.temperature for p in day.points))
        self.assertEqual(day.low, min(p.temperature for p in day.points))

    def test_day_lengths_across_dst(self):
        for now, expected in [
            (datetime(2026, 3, 28, 23, tzinfo=UTC), 23),
            (datetime(2026, 10, 24, 22, tzinfo=UTC), 25),
        ]:
            with self.subTest(now=now):
                day = summarize(demo_payload(now), now)[0]
                self.assertEqual(day.expected_hours, expected)
                self.assertEqual(day.covered_hours, expected)
                self.assertEqual(len(day.details), 8)

    def test_precipitation_1h_preferred_and_6h_not_double_counted(self):
        start = NOW.replace(minute=0)
        rows = [
            entry(start, one=0.2, six=50),
            entry(start + timedelta(hours=1), six=2),
            entry(start + timedelta(hours=2), one=10),
            entry(start + timedelta(hours=7), one=0.4),
        ]
        day = summarize(payload_for(rows), NOW)[0]
        self.assertAlmostEqual(day.precipitation, 2.6)
        self.assertEqual(day.covered_hours, 8)
        self.assertLess(day.covered_hours, day.expected_hours)
        self.assertEqual(day.points[1].precipitation, (2.0, 6))

    def test_interval_cannot_cross_midnight(self):
        now = datetime(2026, 12, 28, 20, 0, tzinfo=UTC)
        day = summarize(payload_for([entry(now, six=10)]), now)[0]
        self.assertIsNone(day.precipitation)
        self.assertEqual(day.covered_hours, 0)

    def test_missing_fields_are_not_zero(self):
        day = summarize(payload_for([entry(NOW.replace(minute=0), temp=2)]), NOW)[0]
        self.assertIsNone(day.precipitation)
        self.assertEqual(day.high, 2)
        self.assertEqual(day.reference.symbol, "unknown")
        self.assertEqual(day.expected_hours, 15)

    def test_missing_future_dates(self):
        days = summarize(payload_for([entry(NOW.replace(minute=0))]), NOW)
        self.assertEqual(len(days), 3)
        self.assertEqual(days[1].points, ())
        self.assertIsNone(days[2].high)

    def test_old_data_not_displayed_as_future(self):
        data = demo_payload(NOW - timedelta(days=10))
        self.assertFalse(any(d.points for d in summarize(data, NOW)))

    def test_sorted_unique_and_invalid_entries(self):
        data = payload_for(
            [
                entry(NOW + timedelta(hours=1)),
                {"bad": "row"},
                entry(NOW, temp=1),
                entry(NOW, temp=2),
            ]
        )
        points = parse_points(data)
        self.assertEqual(len(points), 2)
        self.assertEqual(points[0].temperature, 2)
        self.assertLess(points[0].time, points[1].time)

    def test_bad_forecast_rejected(self):
        with self.assertRaises(ValueError):
            parse_points(payload_for([]))

    def test_model_timestamp_and_symbols(self):
        self.assertEqual(model_updated(demo_payload(NOW)), NOW)
        self.assertEqual(symbol_info("clearsky_night"), ("clear", "Clear sky", True))
        self.assertEqual(symbol_info("heavyrainshowersandthunder_day")[0], "thunder")
        self.assertEqual(symbol_info("lightsnow")[1], "Light snow")
        self.assertEqual(compass(225), "SW")
        self.assertEqual(compass(359), "N")
        self.assertEqual(compass(None), "—")


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "forecast.json"
        self.calls = []
        self.body = json.dumps(demo_payload(NOW)).encode()
        self.modified = format_datetime(NOW - timedelta(minutes=10), usegmt=True)
        self.expires = format_datetime(NOW + timedelta(hours=1), usegmt=True)

    def tearDown(self):
        self.tmp.cleanup()

    def client(self, *responses):
        queue = iter(responses)

        def opener(request, timeout):
            self.calls.append((request, timeout))
            response = next(queue)
            if isinstance(response, Exception):
                raise response
            return response

        return ForecastClient(
            "test-contact@example.invalid",
            cache_path=self.path,
            opener=opener,
            jitter_seconds=0,
        )

    def response(self):
        return FakeResponse(
            gzip.compress(self.body),
            {
                "Content-Encoding": "gzip",
                "Expires": self.expires,
                "Last-Modified": self.modified,
            },
        )

    def test_gzip_cache_and_expiry_conditional_request(self):
        not_modified = HTTPError(
            API_URL,
            304,
            "Not modified",
            {"Expires": format_datetime(NOW + timedelta(hours=2), usegmt=True)},
            None,
        )
        client = self.client(self.response(), not_modified)
        first = client.refresh(NOW)
        self.assertEqual(first.status, "live")
        self.assertEqual(first.record.payload, json.loads(self.body))
        self.assertTrue(self.path.exists())
        request, timeout = self.calls[0]
        self.assertEqual(timeout, 15)
        self.assertIn("OsloWeatherDashboard", request.get_header("User-agent"))
        self.assertEqual(request.get_header("Accept-encoding"), "gzip, deflate")
        self.assertEqual(client.refresh(NOW + timedelta(minutes=45)).status, "cached")
        self.assertEqual(len(self.calls), 1)
        later = client.refresh(NOW + timedelta(hours=1, minutes=1))
        self.assertEqual(later.status, "live")
        self.assertEqual(later.record.payload, first.record.payload)
        self.assertEqual(
            self.calls[1][0].get_header("If-modified-since"), self.modified
        )
        self.assertEqual(CacheRecord.load(self.path), later.record)

    def test_disk_cache_survives_restart(self):
        client = self.client(self.response())
        client.refresh(NOW)
        restarted = self.client()
        result = restarted.refresh(NOW + timedelta(minutes=5))
        self.assertEqual(result.status, "cached")
        self.assertEqual(len(self.calls), 1)

    def test_offline_retains_cache_and_backs_off(self):
        client = self.client(self.response(), URLError("offline"))
        good = client.refresh(NOW).record
        offline = client.refresh(NOW + timedelta(hours=2))
        self.assertEqual(offline.status, "offline")
        self.assertEqual(offline.record, good)
        self.assertEqual(
            client.refresh(NOW + timedelta(hours=2, minutes=2)).status, "offline"
        )
        self.assertEqual(len(self.calls), 2)

    def test_429_retry_after(self):
        error = HTTPError(
            API_URL, 429, "Too many requests", {"Retry-After": "3600"}, None
        )
        client = self.client(error, self.response())
        self.assertEqual(client.refresh(NOW).status, "unavailable")
        client.refresh(NOW + timedelta(minutes=30))
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(client.refresh(NOW + timedelta(hours=1)).status, "live")

    def test_corrupt_disk_cache_is_ignored(self):
        self.path.write_text("{bad JSON", encoding="utf-8")
        self.assertIsNone(CacheRecord.load(self.path))
        self.assertEqual(self.client(self.response()).refresh(NOW).status, "live")

    def test_invalid_server_data_does_not_replace_cache(self):
        client = self.client(self.response(), FakeResponse(b'{"unexpected": 1}'))
        old = client.refresh(NOW).record
        self.assertEqual(client.refresh(NOW + timedelta(hours=2)).status, "offline")
        self.assertEqual(CacheRecord.load(self.path), old)

    def test_missing_expiry_uses_default_interval(self):
        client = self.client(FakeResponse(self.body))
        record = client.refresh(NOW).record
        self.assertEqual(record.expires_at, NOW + timedelta(minutes=30))
        self.assertEqual(client.refresh(NOW + timedelta(minutes=29)).status, "cached")

    def test_empty_contact_rejected(self):
        with self.assertRaises(ValueError):
            ForecastClient(" ")


if __name__ == "__main__":
    unittest.main()
