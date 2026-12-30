"""Offline tests for weather, stats, reminders, and host snapshot."""

from __future__ import annotations

import sys
import tempfile
import types
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))


def _install_fakes():
    if "requests" not in sys.modules:
        fake = types.ModuleType("requests")

        class Timeout(Exception):
            pass

        class RequestException(Exception):
            pass

        fake.Timeout = Timeout
        fake.RequestException = RequestException
        fake.get = Mock()
        fake.post = Mock()
        sys.modules["requests"] = fake
    if "win32crypt" not in sys.modules:
        crypt = types.ModuleType("win32crypt")

        def protect(data, *args, **kwargs):
            return b"DPAPI" + data

        def unprotect(blob, *args, **kwargs):
            return ("superjoker", blob[5:])

        crypt.CryptProtectData = protect
        crypt.CryptUnprotectData = unprotect
        sys.modules["win32crypt"] = crypt


_install_fakes()

from services import CITY_COORDS, RuntimeServices  # noqa: E402
from store import Store  # noqa: E402
import i18n  # noqa: E402


class _Resp:
    def __init__(self, payload, status=200):
        self.status_code = status
        self._payload = payload
        self.closed = False

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError("http")

    def close(self):
        self.closed = True


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=APP_DIR)
        self.store = Store(Path(self._tmp.name))
        self.services = RuntimeServices(self.store)

    def tearDown(self):
        self.services.close()
        self._tmp.cleanup()

    def test_nanjing_is_default_hardcoded(self):
        self.assertEqual(CITY_COORDS["南京"], (32.0603, 118.7969))
        self.assertEqual(self.store.snapshot()["settings"]["city"], "南京")

    def test_forecast_uses_open_meteo_and_closes(self):
        payload = {
            "current": {"temperature_2m": 8.2, "weather_code": 2},
            "daily": {
                "temperature_2m_max": [10],
                "temperature_2m_min": [4],
                "sunrise": ["2026-12-29T06:55"],
                "sunset": ["2026-12-29T17:02"],
            },
            "hourly": {
                "time": ["2026-12-29T00:00", "2026-12-29T03:00", "2026-12-29T06:00", "2026-12-29T09:00", "2026-12-29T12:00"],
                "temperature_2m": [5, 4, 6, 8, 9],
            },
        }
        resp = _Resp(payload)
        with patch("requests.get", return_value=resp) as get:
            self.services.refresh_weather()
        extra = self.services.snapshot_extra()
        self.assertEqual(extra["weather"]["city"], "南京")
        self.assertEqual(extra["weather"]["source"], "Open-Meteo")
        self.assertEqual(extra["weather"]["desc"], "多云")
        self.assertTrue(resp.closed)
        url = get.call_args.args[0]
        self.assertEqual(url, "https://api.open-meteo.com/v1/forecast")
        self.assertEqual(get.call_args.kwargs["allow_redirects"], False)
        self.assertEqual(get.call_args.kwargs["params"]["latitude"], 32.0603)

    def test_unknown_city_geocodes(self):
        geo = _Resp({"results": [{"latitude": 35.0, "longitude": 139.0}]})
        forecast = _Resp(
            {
                "current": {"temperature_2m": 12, "weather_code": 0},
                "daily": {
                    "temperature_2m_max": [14],
                    "temperature_2m_min": [8],
                    "sunrise": ["2026-12-29T06:40"],
                    "sunset": ["2026-12-29T16:50"],
                },
                "hourly": {"time": [], "temperature_2m": []},
            }
        )
        self.store.change("settings", {"city": "Osaka"})

        def fake_get(url, params=None, timeout=None, allow_redirects=None):
            if "geocoding-api.open-meteo.com" in url:
                return geo
            return forecast

        with patch("requests.get", side_effect=fake_get):
            self.services.refresh_weather()
        weather = self.services.snapshot_extra()["weather"]
        self.assertEqual(weather["lat"], 35.0)
        self.assertEqual(weather["lon"], 139.0)

    def test_blocked_host(self):
        with self.assertRaises(RuntimeError):
            self.services._get_json("https://example.com/x", {})

    def test_reminder_and_dismiss(self):
        now = datetime.now()
        self.store.change(
            "task_add",
            {"title": "开会", "time": now.strftime("%H:%M"), "date": now.strftime("%Y-%m-%d")},
        )
        item = self.services.due_reminder()
        self.assertIsNotNone(item)
        self.assertEqual(item["title"], "开会")
        self.services.dismiss_reminder(item["key"])
        self.assertIsNone(self.services.due_reminder())

    def test_i18n_switch(self):
        self.assertIn("中文", i18n.t("zh", "system"))
        self.assertIn("English", i18n.t("en", "system"))
        self.store.change("settings", {"lang": "en"})
        self.assertEqual(i18n.lang_of(self.store), "en")


class HostTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=APP_DIR)
        self._env = patch.dict("os.environ", {"SJ_TEST_ROOT": self._tmp.name})
        self._env.start()

    def tearDown(self):
        self._env.stop()
        self._tmp.cleanup()

    def test_snapshot_hides_key_and_exposes_widget_flag(self):
        import app as app_mod

        host = app_mod.AppHost(widget=False)
        host.store.change("key", {"value": "should-not-leak"})
        forecast = {
            "current": {"temperature_2m": 8.2, "weather_code": 2, "time": "2026-12-30T14:00"},
            "daily": {
                "temperature_2m_max": [10],
                "temperature_2m_min": [4],
                "sunrise": ["2026-12-30T06:55"],
                "sunset": ["2026-12-30T17:02"],
            },
            "hourly": {"time": ["2026-12-30T14:00"], "temperature_2m": [8.2]},
        }
        with patch("requests.get", return_value=_Resp(forecast)):
            snap = host.snapshot()
        dumped = str(snap)
        self.assertNotIn("should-not-leak", dumped)
        self.assertTrue(snap["hasKey"])
        self.assertFalse(snap["widgetMode"])
        self.assertEqual(app_mod.user_root(), Path(self._tmp.name))
        api = app_mod.JsApi(host)
        self.assertFalse(hasattr(api, "store"))
        self.assertEqual(api.show_map(), {"ok": True})
        host.shutdown()


if __name__ == "__main__":
    unittest.main(verbosity=2)
