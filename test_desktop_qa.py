"""Offline desktop QA. Fake data, isolated temp dirs, mocked network. No mic or window."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

APP_DIR = Path(__file__).resolve().parent
HUD_DIR = APP_DIR / "hud"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))


import brain  # noqa: E402
from services import RuntimeServices  # noqa: E402
from store import Store  # noqa: E402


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


def _forecast(temp):
    return _Resp(
        {
            "current": {"temperature_2m": temp, "weather_code": 0, "time": "2026-12-30T14:00"},
            "daily": {
                "temperature_2m_max": [temp + 1],
                "temperature_2m_min": [temp - 1],
                "sunrise": ["2026-12-30T06:55"],
                "sunset": ["2026-12-30T17:02"],
            },
            "hourly": {"time": ["2026-12-30T14:00"], "temperature_2m": [temp]},
        }
    )


class AgendaAndMemoryTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=APP_DIR)
        self.store = Store(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_chinese_and_english_reminder_commands(self):
        cases = [
            ("明天8点提醒我交作业", "交作业", "08:00", 1),
            ("今天晚上八点提醒我开会", "开会", "20:00", 0),
            ("今天下午3点提醒我取快递", "取快递", "15:00", 0),
            ("今天 15:00 提醒我写代码", "写代码", "15:00", 0),
            ("明天晚上八点半提醒我跑步", "跑步", "20:30", 1),
            ("remind me tomorrow at 09:30 to call home", "call home", "09:30", 1),
            ("remind me today at 3 pm to stretch", "stretch", "15:00", 0),
            ("remind me today at 3pm to stretch", "stretch", "15:00", 0),
            ("remind me tomorrow at 12 am to sleep", "sleep", "00:00", 1),
            ("remind me tomorrow at 12 pm to eat", "eat", "12:00", 1),
        ]
        for text, title, stamp, day_offset in cases:
            answer = brain.reply(self.store, text, None, None)
            self.assertIn(title, answer, text)
            match = [item for item in self.store.snapshot()["tasks"] if item["title"] == title]
            self.assertTrue(match, text)
            self.assertEqual(match[-1]["time"], stamp, text)
            expected = (datetime.now() + timedelta(days=day_offset)).strftime("%Y-%m-%d")
            self.assertEqual(match[-1]["date"], expected, text)

    def test_invalid_reminder_time_is_rejected(self):
        answer = brain.reply(self.store, "今天25点提醒我无效", None, None)
        self.assertIn("时间", answer)
        self.assertEqual(self.store.snapshot()["tasks"], [])

    def test_empty_remember_does_not_store_punctuation(self):
        zh = brain.reply(self.store, "记住：", None, None)
        en_store_lang = brain.reply(self.store, "记住", None, None)
        self.assertIn("空", zh)
        self.assertIn("空", en_store_lang)
        self.store.change("settings", {"lang": "en"})
        en = brain.reply(self.store, "remember:", None, None)
        bare = brain.reply(self.store, "remember", None, None)
        self.assertIn("empty", en.lower())
        self.assertIn("empty", bare.lower())
        self.assertEqual(self.store.snapshot()["memories"], [])

    def test_memory_add_list_delete_and_limit(self):
        remembered = brain.reply(self.store, "记住桌面助手只在本机保存记忆", None, None)
        self.assertIn("本机", remembered)
        listed = brain.reply(self.store, "列出记忆", None, None)
        self.assertIn("本机", listed)
        mem_id = self.store.snapshot()["memories"][0]["id"]
        self.store.change("memory_delete", {"id": mem_id})
        self.assertEqual(self.store.snapshot()["memories"], [])
        with self.assertRaises(ValueError):
            self.store.change("memory_add", {"text": "x" * 201})

    def test_clear_history_keeps_tasks_and_memories(self):
        today = datetime.now().strftime("%Y-%m-%d")
        self.store.change("task_add", {"title": "keep-task", "time": "18:00", "date": today})
        self.store.change("memory_add", {"text": "keep-memory"})
        self.store.append_turn("hello", "hi")
        self.store.change("clear_history", {})
        snap = self.store.snapshot()
        self.assertEqual(snap["history"], [])
        self.assertEqual(snap["tasks"][0]["title"], "keep-task")
        self.assertEqual(snap["memories"][0]["text"], "keep-memory")


class ReminderDueTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=APP_DIR)
        self.store = Store(Path(self._tmp.name))
        self.services = RuntimeServices(self.store)

    def tearDown(self):
        self.services.close()
        self._tmp.cleanup()

    def test_current_minute_and_overdue_reminders(self):
        now = datetime(2026, 12, 30, 14, 30)
        today = now.strftime("%Y-%m-%d")
        current = now.strftime("%H:%M")
        past = (now - timedelta(minutes=3)).strftime("%H:%M")
        future = (now + timedelta(minutes=3)).strftime("%H:%M")
        with patch("services.datetime") as clock:
            clock.now.return_value = now
            clock.side_effect = lambda *args, **kwargs: datetime(*args, **kwargs)
            self.store.change("task_add", {"title": "later", "time": future, "date": today})
            self.assertIsNone(self.services.due_reminder())
            self.store.change("task_add", {"title": "missed", "time": past, "date": today})
            overdue = self.services.due_reminder()
            self.assertIsNotNone(overdue)
            self.assertEqual(overdue["title"], "missed")
            self.services.dismiss_reminder(overdue["key"])
            self.store.change("task_add", {"title": "now", "time": current, "date": today})
            current_due = self.services.due_reminder()
            self.assertEqual(current_due["title"], "now")
            self.services.dismiss_reminder(current_due["key"])
            self.assertIsNone(self.services.due_reminder())

    def test_done_or_untimed_tasks_do_not_remind(self):
        now = datetime(2026, 12, 30, 14, 30)
        today = now.strftime("%Y-%m-%d")
        self.store.change("task_add", {"title": "untimed", "time": "", "date": today})
        self.store.change("task_add", {"title": "done-task", "time": now.strftime("%H:%M"), "date": today})
        task_id = [item["id"] for item in self.store.snapshot()["tasks"] if item["title"] == "done-task"][0]
        self.store.change("task_toggle", {"id": task_id})
        with patch("services.datetime") as clock:
            clock.now.return_value = now
            self.assertIsNone(self.services.due_reminder())


class WeatherAndStatsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=APP_DIR)
        self.store = Store(Path(self._tmp.name))
        self.services = RuntimeServices(self.store)

    def tearDown(self):
        self.services.close()
        self._tmp.cleanup()

    def test_city_switch_replaces_weather(self):
        def fake_get(url, params=None, timeout=None, allow_redirects=None):
            self.assertIn("open-meteo.com", url)
            lat = params.get("latitude")
            if lat == 32.0603:
                return _forecast(8)
            if lat == 31.2304:
                return _forecast(12)
            raise AssertionError("unexpected coords")

        with patch("requests.get", side_effect=fake_get):
            self.services.refresh_weather()
            first = self.services.snapshot_extra()["weather"]
            self.assertEqual(first["city"], "南京")
            self.assertEqual(first["temp"], 8)
            self.store.change("settings", {"city": "上海"})
            switched = self.services.snapshot_extra()
        self.assertEqual(switched["weather"]["city"], "上海")
        self.assertEqual(switched["weather"]["temp"], 12)
        self.assertEqual(switched["weather"]["lat"], 31.2304)

    def test_weather_failure_then_retry(self):
        with patch("requests.get", side_effect=RuntimeError("offline")):
            self.services.refresh_weather()
            failed = self.services.snapshot_extra()
        self.assertIsNone(failed["weather"])
        self.assertTrue(failed["weatherError"])
        self.services._weather_at = time.time() - 61
        with patch("requests.get", return_value=_forecast(9)):
            recovered = self.services.snapshot_extra()
        self.assertEqual(recovered["weather"]["temp"], 9)
        self.assertFalse(recovered["weatherError"])

    def test_english_weather_labels(self):
        self.store.change("settings", {"lang": "en", "city": "南京"})
        with patch("requests.get", return_value=_forecast(7)):
            self.services.refresh_weather()
            weather = self.services.snapshot_extra()["weather"]
        self.assertEqual(weather["city"], "Nanjing")
        self.assertEqual(weather["desc"], "Clear")

    def test_unknown_city_geocode_is_mocked(self):
        self.store.change("settings", {"city": "Osaka"})
        geo = _Resp({"results": [{"latitude": 34.69, "longitude": 135.50}]})

        def fake_get(url, params=None, timeout=None, allow_redirects=None):
            if "geocoding-api.open-meteo.com" in url:
                return geo
            if "api.open-meteo.com" in url:
                return _forecast(11)
            raise AssertionError(url)

        with patch("requests.get", side_effect=fake_get):
            self.services.refresh_weather()
            weather = self.services.snapshot_extra()["weather"]
        self.assertEqual(weather["lat"], 34.69)
        self.assertEqual(weather["lon"], 135.50)

    def test_system_stats_with_fake_psutil(self):
        fake = types.ModuleType("psutil")
        fake.cpu_percent = lambda interval=None: 12.5
        fake.virtual_memory = lambda: types.SimpleNamespace(percent=34.0)
        fake.sensors_battery = lambda: types.SimpleNamespace(percent=56.0)
        fake.net_io_counters = lambda: types.SimpleNamespace(bytes_sent=1000, bytes_recv=2000)
        with patch.dict(sys.modules, {"psutil": fake}):
            first = self.services.system_stats()
            second = self.services.system_stats()
        self.assertEqual(first["cpu"], 12.5)
        self.assertEqual(first["memory"], 34.0)
        self.assertEqual(first["battery"], 56.0)
        self.assertEqual(second["net"], 0.0)

    def test_system_stats_survive_missing_psutil(self):
        with patch.dict(sys.modules, {"psutil": None}):
            stats = self.services.system_stats()
        self.assertEqual(stats, {"cpu": None, "memory": None, "battery": None, "net": 0.0})


class PersistencePrivacyHostTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=APP_DIR)
        self.root = Path(self._tmp.name)
        self._env = patch.dict(os.environ, {"SJ_TEST_ROOT": str(self.root)})
        self._env.start()

    def tearDown(self):
        self._env.stop()
        self._tmp.cleanup()

    def test_restart_reads_saved_settings_tasks_memories(self):
        store = Store(self.root)
        today = datetime.now().strftime("%Y-%m-%d")
        store.change("settings", {"city": "苏州", "lang": "en", "rings": 1})
        store.change("task_add", {"title": "persist-task", "time": "09:00", "date": today})
        store.change("memory_add", {"text": "persist-memory"})
        store.append_turn("persist-q", "persist-a")
        again = Store(self.root)
        snap = again.snapshot()
        self.assertEqual(snap["settings"]["city"], "苏州")
        self.assertEqual(snap["settings"]["lang"], "en")
        self.assertEqual(snap["settings"]["rings"], 1)
        self.assertEqual(snap["tasks"][0]["title"], "persist-task")
        self.assertEqual(snap["memories"][0]["text"], "persist-memory")
        self.assertEqual(snap["history"][-1]["content"], "persist-a")

    def test_corrupt_store_is_quarantined(self):
        (self.root / "store.json").write_text("{not json", encoding="utf-8")
        store = Store(self.root)
        self.assertEqual(store.snapshot()["settings"]["city"], "南京")
        self.assertTrue((self.root / "store.json.corrupt").is_file())
        raw = json.loads((self.root / "store.json").read_text(encoding="utf-8"))
        self.assertEqual(raw["settings"]["city"], "南京")

    def test_snapshot_and_store_file_hide_key(self):
        store = Store(self.root)
        store.change("key", {"value": "qa-fake-key-not-real"})
        snap = store.snapshot()
        dumped = json.dumps(snap, ensure_ascii=False)
        self.assertTrue(snap["hasKey"])
        self.assertNotIn("qa-fake-key-not-real", dumped)
        raw = (self.root / "store.json").read_text(encoding="utf-8")
        self.assertNotIn("qa-fake-key-not-real", raw)
        store.change("key", {"value": ""})
        self.assertFalse(store.snapshot()["hasKey"])

    def test_host_privacy_lang_widget_and_mocked_weather(self):
        import app as app_mod

        host = app_mod.AppHost(widget=False)
        host.store.change("key", {"value": "host-fake-key"})
        self.assertTrue(host.change("settings", {"lang": "en"})["ok"])
        self.assertEqual(host.store.snapshot()["settings"]["lang"], "en")
        self.assertEqual(host.voice_engine.lang, "en")
        self.assertTrue(host.widget(True)["ok"])
        self.assertTrue(host.widget_mode)
        self.assertTrue(host.widget(False)["ok"])
        self.assertFalse(host.widget_mode)
        host.store.append_turn("q", "a")
        self.assertTrue(host.change("clear_history", {})["ok"])
        self.assertEqual(host.store.snapshot()["history"], [])
        self.assertEqual(host._last_reply, "")
        api = app_mod.JsApi(host)
        self.assertFalse(hasattr(api, "get_key"))
        self.assertFalse(hasattr(api, "store"))
        with patch("requests.get", return_value=_forecast(6)):
            snap = api.snapshot()
        dumped = json.dumps(snap, ensure_ascii=False)
        self.assertNotIn("host-fake-key", dumped)
        self.assertTrue(snap["hasKey"])
        self.assertEqual(snap["settings"]["lang"], "en")
        self.assertIn("system", snap)
        host.shutdown()

    def test_host_snapshot_does_not_use_real_network(self):
        import app as app_mod

        host = app_mod.AppHost()
        with patch("requests.get", side_effect=AssertionError("network blocked")):
            snap = host.snapshot()
        self.assertIsNone(snap.get("weather"))
        self.assertTrue(snap.get("weatherError"))
        host.shutdown()


class HudStaticTests(unittest.TestCase):
    def test_four_views_shortcuts_widget_and_language(self):
        live = (HUD_DIR / "live.js").read_text(encoding="utf-8")
        ui = (HUD_DIR / "ui.js").read_text(encoding="utf-8")
        locale = (HUD_DIR / "locale.js").read_text(encoding="utf-8")
        self.assertIn('["base", "focus", "earth", "widget"]', live)
        self.assertIn('/^[1-4]$/.test(event.key)', live)
        self.assertIn('window.sjSwitchView(+event.key - 1)', live)
        self.assertIn('event.key.toLowerCase() === "t"', live)
        self.assertIn('event.key.toLowerCase() === "r"', live)
        self.assertIn('event.key === "F11"', live)
        self.assertIn('event.key === "Escape"', live)
        self.assertIn("typing(event.target)", live)
        self.assertIn('await bridge.widget(n === 3)', live)
        self.assertIn('window.sjSwitchView(el.dataset.sj === "widget-off" ? 0 : 3)', ui)
        self.assertIn('data-sj="widget-off"', ui)
        self.assertIn('setAttribute("data-sj", "lang")', ui)
        self.assertIn('callApi("change", "settings", { lang: next })', ui)
        self.assertIn("if (n === 3)", ui)
        self.assertIn('zh:', locale)
        self.assertIn('en:', locale)
        self.assertIn("Waiting for wake word", locale)
        self.assertNotIn("getUserMedia", ui)
        self.assertNotIn("getUserMedia", live)

    def test_clear_history_asks_confirmation(self):
        ui = (HUD_DIR / "ui.js").read_text(encoding="utf-8")
        self.assertIn('T("confirmHistory")', ui)
        self.assertIn('callApi("change", "clear_history", {})', ui)


if __name__ == "__main__":
    unittest.main(verbosity=2)
